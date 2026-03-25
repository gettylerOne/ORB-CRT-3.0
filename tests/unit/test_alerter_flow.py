import importlib
import os
import sys
from unittest.mock import AsyncMock
from unittest.mock import patch


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SERVICES_ROOT = os.path.join(WORKSPACE_ROOT, "services")
ALERTER_PATH = os.path.join(SERVICES_ROOT, "alerter")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


def test_deliver_endpoint_persists_initial_attempt(monkeypatch):
    from starlette.testclient import TestClient

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ALERTER_PATH)

    original_path = sys.path.copy()
    sys.path = [os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    try:
        alerter_app = importlib.import_module("app.main")
        with patch.object(alerter_app, "get_next_attempt_number", AsyncMock(return_value=1)), patch.object(
            alerter_app,
            "deliver_via_telegram",
            AsyncMock(
                return_value=importlib.import_module("app.schemas").DeliveryAttemptResult(
                    attempt_number=1,
                    delivery_status="delivered",
                    provider_response={"ok": True},
                )
            ),
        ), patch.object(
            alerter_app,
            "persist_delivery_attempt",
            AsyncMock(
                return_value=importlib.import_module("app.schemas").PersistedDeliveryAttempt(
                    alert_event_id=91,
                    delivery_attempt_id=501,
                    attempt_number=1,
                    delivery_status="delivered",
                )
            ),
        ):
            with TestClient(alerter_app.app) as client:
                response = client.post(
                    "/deliver",
                    json={
                        "alerts": [
                            {
                                "alert_event_id": 91,
                                "raw_bar_id": 77,
                                "session_day": "2026-03-24",
                                "instrument": "MES",
                                "strategy": "CRT-P8b",
                                "strategy_name": "CRT-P8b",
                                "alert_id": "crt-1",
                                "alert_text": "crt fired",
                                "provisional": True,
                                "direction": "SHORT",
                                "entry": "100",
                                "stop": "101",
                                "target": "98",
                                "qualification_basis": "entry_admitted",
                                "setup_id": "crt-1",
                                "surfaced_at": "2026-03-24T13:50:00Z",
                                "source_phase": "crt_entry_admitted_waiting_progress",
                                "decision_payload": {},
                            }
                        ]
                    },
                )
        assert response.status_code == 200
        assert response.json()["results"] == [
            {
                "alert_event_id": 91,
                "delivery_attempt_id": 501,
                "attempt_number": 1,
                "delivery_status": "delivered",
            }
        ]
    finally:
        _reset_app_modules()
        sys.path = original_path
