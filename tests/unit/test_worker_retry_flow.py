import importlib
import os
import sys
from datetime import datetime
from datetime import timedelta
from unittest.mock import AsyncMock
from unittest.mock import patch
from zoneinfo import ZoneInfo


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SERVICES_ROOT = os.path.join(WORKSPACE_ROOT, "services")
WORKER_PATH = os.path.join(SERVICES_ROOT, "worker")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


def test_worker_run_once_retries_due_attempt(monkeypatch):
    from starlette.testclient import TestClient

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.setenv("WORKER_ENABLE_POLL_LOOP", "false")
    monkeypatch.chdir(WORKER_PATH)

    original_path = sys.path.copy()
    sys.path = [os.path.abspath(WORKER_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(WORKER_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    try:
        worker_app = importlib.import_module("app.main")
        candidate = importlib.import_module("app.schemas").RetryCandidate(
            alert_event_id=91,
            alert_id="crt-1",
            instrument="MES-RETRY",
            attempt_number=2,
            next_attempt_at=datetime.now(ZoneInfo("America/Chicago")) - timedelta(seconds=1),
        )
        alert_event = importlib.import_module("services.shared.db.models").AlertEvent(
            id=91,
            market_bar_id=77,
            alert_id="crt-1",
            setup_id="MES:crt-1",
            alert_type="surfaced",
            strategy="CRT-P8b",
            strategy_name="CRT-P8b",
            session_day=datetime(2026, 3, 24, tzinfo=ZoneInfo("America/Chicago")).date(),
            instrument="MES-RETRY",
            direction="SHORT",
            entry="100",
            stop="101",
            target="98",
            provisional=True,
            qualification_basis="entry_admitted",
            dedupe_key="MES-RETRY:crt-1",
            surfaced_at=datetime(2026, 3, 24, 8, 50, tzinfo=ZoneInfo("America/Chicago")),
            created_at=datetime(2026, 3, 24, 8, 50, tzinfo=ZoneInfo("America/Chicago")),
        )
        with patch.object(worker_app, "get_retry_candidates", AsyncMock(return_value=[candidate])), patch.object(
            worker_app, "get_alert_delivery_payload", AsyncMock(return_value=alert_event)
        ), patch.object(
            worker_app, "retry_telegram_delivery", AsyncMock(return_value=("delivered", {"ok": True}))
        ), patch.object(
            worker_app, "persist_retry_attempt", AsyncMock(return_value=501)
        ) as persist_mock:
            with TestClient(worker_app.app) as client:
                response = client.post("/run-once")

        assert response.status_code == 200
        assert response.json() == {
            "processed": [{"alert_event_id": 91, "attempt_number": 2, "delivery_status": "delivered"}],
            "count": 1,
        }
        persist_mock.assert_awaited_once()
    finally:
        _reset_app_modules()
        sys.path = original_path
