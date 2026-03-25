import importlib
import os
import sys
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SERVICES_ROOT = os.path.join(WORKSPACE_ROOT, "services")
ENGINE_PATH = os.path.join(SERVICES_ROOT, "engine")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


@pytest.fixture()
def engine_app(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ENGINE_PATH)

    original_path = sys.path.copy()
    engine_path = os.path.abspath(ENGINE_PATH)
    workspace_root = os.path.abspath(WORKSPACE_ROOT)
    sys.path = [engine_path, workspace_root] + [
        p
        for p in original_path
        if os.path.abspath(p) not in {engine_path, workspace_root}
    ]

    _reset_app_modules()
    try:
        module = importlib.import_module("app.main")
        yield module
    finally:
        _reset_app_modules()
        sys.path = original_path


def test_ingest_persists_one_session_snapshot(engine_app):
    from starlette.testclient import TestClient

    payload = {
        "raw_bar_id": 777,
        "instrument": "MES",
        "ts": "2026-03-24T13:45:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }
    persist_result = importlib.import_module("app.schemas").PersistedSessionSnapshot(
        session_snapshot_id=55
    )

    with patch.object(
        engine_app, "persist_session_snapshot", AsyncMock(return_value=persist_result)
    ) as persist_mock:
        with TestClient(engine_app.app) as client:
            response = client.post("/ingest", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "status": "accepted",
        "raw_bar_id": 777,
        "session_snapshot_id": 55,
        "suppressed": False,
    }
    assert persist_mock.await_count == 1
    assert persist_mock.await_args.args[1] == 777


def test_off_hours_bars_are_marked_suppressed(engine_app):
    from starlette.testclient import TestClient

    payload = {
        "raw_bar_id": 888,
        "instrument": "MES",
        "ts": "2026-03-24T15:30:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }
    persist_result = importlib.import_module("app.schemas").PersistedSessionSnapshot(
        session_snapshot_id=56
    )

    with patch.object(
        engine_app, "persist_session_snapshot", AsyncMock(return_value=persist_result)
    ):
        with TestClient(engine_app.app) as client:
            response = client.post("/ingest", json=payload)
            last_response = client.get("/ingest/last")

    assert response.status_code == 200
    assert response.json() == {
        "status": "accepted",
        "raw_bar_id": 888,
        "session_snapshot_id": 56,
        "suppressed": True,
    }
    last_bar = last_response.json()["last_bar"]
    assert last_bar["session_phase"] == "outside_trade_window"
    assert last_bar["suppression_reason"] == "outside_trade_window"
    assert last_bar["eligible_trade_window"] is False
    assert last_bar["in_or_window"] is False
