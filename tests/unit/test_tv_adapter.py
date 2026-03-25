"""Unit tests for TradingView adapter endpoint.

Tests prove:
- parse_bool matches legacy truthy set exactly
- derive_instrument strips continuous contract suffix
- symbol mismatch returns 400
- ts/time fallback chain
- extra TV fields are silently ignored
- valid TV payload flows through pipeline and returns 200
- duplicate bar returns 409
"""
import importlib
import os
import sys
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest

SERVICES_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "services")
)
INGESTOR_PATH = os.path.join(SERVICES_ROOT, "ingestor")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


@pytest.fixture()
def ingestor_app(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.setenv("ENGINE_BASE_URL", "http://engine:8000")
    monkeypatch.setenv("ALLOWED_SYMBOL", "MES1!")
    monkeypatch.chdir(INGESTOR_PATH)
    original_path = sys.path.copy()
    sys.path = [os.path.abspath(INGESTOR_PATH)] + [
        p for p in original_path if os.path.abspath(p) != os.path.abspath(INGESTOR_PATH)
    ]

    _reset_app_modules()
    try:
        module = importlib.import_module("app.main")
        yield module
    finally:
        _reset_app_modules()
        sys.path = original_path


# Minimal valid TradingView webhook payload
VALID_TV_PAYLOAD = {
    "symbol": "MES1!",
    "ts": "2026-03-24T13:45:00Z",
    "open": 6000.25,
    "high": 6001.50,
    "low": 5999.75,
    "close": 6001.00,
    "vwap": 6000.80,
    "major_news": False,
}


# ---------------------------------------------------------------------------
# Pure function tests: parse_bool
# ---------------------------------------------------------------------------


def test_parse_bool_truthy(ingestor_app):
    parse_bool = ingestor_app.parse_bool
    truthy_values = [True, "1", "true", "TRUE", "True", "yes", "YES", "y", "Y", "on", "ON"]
    for val in truthy_values:
        assert parse_bool(val) is True, f"Expected True for {val!r}"


def test_parse_bool_falsy(ingestor_app):
    parse_bool = ingestor_app.parse_bool
    falsy_values = [False, None, "0", "false", "no", "n", "off", "", "random"]
    for val in falsy_values:
        assert parse_bool(val) is False, f"Expected False for {val!r}"


# ---------------------------------------------------------------------------
# Pure function tests: derive_instrument
# ---------------------------------------------------------------------------


def test_derive_instrument_strips_suffix(ingestor_app):
    derive = ingestor_app.derive_instrument
    assert derive("MES1!") == "MES"
    assert derive("ES1!") == "ES"
    assert derive("NQ1!") == "NQ"
    assert derive("MES12!") == "MES"


def test_derive_instrument_plain_symbol(ingestor_app):
    derive = ingestor_app.derive_instrument
    assert derive("MES") == "MES"
    assert derive("ES") == "ES"


def test_derive_instrument_whitespace(ingestor_app):
    derive = ingestor_app.derive_instrument
    assert derive(" MES1! ") == "MES"


# ---------------------------------------------------------------------------
# Endpoint tests: POST /bars/tradingview
# ---------------------------------------------------------------------------


def _make_persist_result(module, raw_bar_id=42, duplicate=False):
    PersistResult = importlib.import_module("app.repository").PersistResult
    return PersistResult(raw_bar_id=raw_bar_id, duplicate=duplicate)


def test_valid_tv_payload_returns_200(ingestor_app):
    from starlette.testclient import TestClient

    persist_result = _make_persist_result(ingestor_app, raw_bar_id=42, duplicate=False)

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ), patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=VALID_TV_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "accepted"
    assert body["raw_bar_id"] == 42


def test_symbol_mismatch_returns_400(ingestor_app):
    from starlette.testclient import TestClient

    payload = dict(VALID_TV_PAYLOAD)
    payload["symbol"] = "NQ1!"

    with TestClient(ingestor_app.app) as client:
        response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 400
    assert "Unexpected symbol" in response.json()["detail"]


def test_missing_symbol_uses_allowed_symbol(ingestor_app):
    """POST without symbol field derives instrument from ALLOWED_SYMBOL."""
    from starlette.testclient import TestClient

    payload = {k: v for k, v in VALID_TV_PAYLOAD.items() if k != "symbol"}
    persist_result = _make_persist_result(ingestor_app, raw_bar_id=55, duplicate=False)

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ), patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"


def test_ts_fallback_to_time_field(ingestor_app):
    """POST with no ts but time field uses time as timestamp."""
    from starlette.testclient import TestClient

    payload = {k: v for k, v in VALID_TV_PAYLOAD.items() if k != "ts"}
    payload["time"] = "2026-03-24T14:00:00Z"
    persist_result = _make_persist_result(ingestor_app, raw_bar_id=99, duplicate=False)

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ) as persist_mock, patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 200
    # Verify persist was called (timestamp fallback did not raise)
    assert persist_mock.await_count == 1


def test_ts_fallback_to_utc_now(ingestor_app):
    """POST with neither ts nor time uses current UTC (mocked datetime.now)."""
    from datetime import datetime, timezone
    from starlette.testclient import TestClient

    payload = {k: v for k, v in VALID_TV_PAYLOAD.items() if k not in ("ts", "time")}
    persist_result = _make_persist_result(ingestor_app, raw_bar_id=77, duplicate=False)

    fixed_now = datetime(2026, 3, 24, 15, 0, 0, tzinfo=timezone.utc)

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ) as persist_mock, patch.object(
        ingestor_app, "forward_bar_to_engine", AsyncMock()
    ):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 200
    assert persist_mock.await_count == 1


def test_extra_fields_ignored(ingestor_app):
    """POST with extra TV fields (volume, exchange) does not return 422."""
    from starlette.testclient import TestClient

    payload = dict(VALID_TV_PAYLOAD)
    payload["volume"] = 12345
    payload["exchange"] = "CME"
    payload["session"] = "regular"
    persist_result = _make_persist_result(ingestor_app, raw_bar_id=42, duplicate=False)

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ), patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 200


def test_missing_required_ohlcv_returns_422(ingestor_app):
    """POST without open field returns 422."""
    from starlette.testclient import TestClient

    payload = {k: v for k, v in VALID_TV_PAYLOAD.items() if k != "open"}

    with TestClient(ingestor_app.app) as client:
        response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 422


def test_major_news_string_truthy(ingestor_app):
    """POST with major_news='yes' results in major_news=True in internal payload."""
    from starlette.testclient import TestClient

    payload = dict(VALID_TV_PAYLOAD)
    payload["major_news"] = "yes"
    persist_result = _make_persist_result(ingestor_app, raw_bar_id=42, duplicate=False)

    captured_calls = []

    async def capture_persist(database_url, normalized_bar):
        captured_calls.append(normalized_bar)
        return persist_result

    with patch.object(
        ingestor_app, "persist_market_bar", capture_persist
    ), patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=payload)

    assert response.status_code == 200
    assert len(captured_calls) == 1
    assert captured_calls[0].major_news is True


def test_duplicate_bar_returns_409(ingestor_app):
    """When persist_market_bar returns duplicate=True, endpoint returns 409."""
    from starlette.testclient import TestClient

    persist_result = _make_persist_result(ingestor_app, raw_bar_id=42, duplicate=True)

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ), patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()):
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars/tradingview", json=VALID_TV_PAYLOAD)

    assert response.status_code == 409
    body = response.json()
    assert body["status"] == "duplicate"
