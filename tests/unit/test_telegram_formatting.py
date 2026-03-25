import importlib
import os
import sys
from datetime import date
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ALERTER_PATH = os.path.join(WORKSPACE_ROOT, "services", "alerter")
CHICAGO = ZoneInfo("America/Chicago")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


def test_orb_message_does_not_add_provisional_marker(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ALERTER_PATH)
    original_path = sys.path.copy()
    sys.path = [os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    try:
        DeliveryRequest = importlib.import_module("app.schemas").DeliveryRequest
        format_telegram_message = importlib.import_module("app.delivery").format_telegram_message
        request = DeliveryRequest(
            alert_event_id=1,
            raw_bar_id=99,
            session_day=date(2026, 3, 24),
            instrument="MES",
            strategy="ORB",
            strategy_name="ORB",
            alert_id="orb-1",
            alert_text="orb fired",
            provisional=False,
            direction="LONG",
            entry=Decimal("100"),
            stop=Decimal("99"),
            target=Decimal("102"),
            setup_id="orb-1",
            surfaced_at=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
            source_phase="watch_long_retest",
            decision_payload={},
        )
        message = format_telegram_message(request)
        assert "provisional=true" not in message
        assert "instrument=MES" in message
        assert "alert_id=orb-1" in message
    finally:
        _reset_app_modules()
        sys.path = original_path
