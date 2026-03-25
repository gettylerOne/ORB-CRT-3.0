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


def test_valid_payload_succeeds(ingestor_app):
    from starlette.testclient import TestClient

    payload = {
        "instrument": "MES",
        "ts": "2026-03-24T13:45:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }
    persist_result = importlib.import_module("app.repository").PersistResult(
        raw_bar_id=101,
        duplicate=False,
    )

    with patch.object(
        ingestor_app, "persist_market_bar", AsyncMock(return_value=persist_result)
    ), patch.object(ingestor_app, "forward_bar_to_engine", AsyncMock()) as forward_mock:
        with TestClient(ingestor_app.app) as client:
            response = client.post("/bars", json=payload)

    assert response.status_code == 202
    assert response.json() == {
        "status": "accepted",
        "raw_bar_id": 101,
        "forwarded": True,
    }
    assert forward_mock.await_count == 1


def test_missing_required_field_returns_422(ingestor_app):
    from starlette.testclient import TestClient

    payload = {
        "instrument": "MES",
        "ts": "2026-03-24T13:45:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
    }

    with TestClient(ingestor_app.app) as client:
        response = client.post("/bars", json=payload)

    assert response.status_code == 422


def test_malformed_type_returns_422(ingestor_app):
    from starlette.testclient import TestClient

    payload = {
        "instrument": "MES",
        "ts": "not-a-timestamp",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }

    with TestClient(ingestor_app.app) as client:
        response = client.post("/bars", json=payload)

    assert response.status_code == 422
