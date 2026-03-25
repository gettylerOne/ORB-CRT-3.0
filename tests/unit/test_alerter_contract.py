import importlib
import os
import sys
from datetime import date
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ALERTER_PATH = os.path.join(WORKSPACE_ROOT, "services", "alerter")
CHICAGO = ZoneInfo("America/Chicago")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


def _load_alerter(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ALERTER_PATH)
    original_path = sys.path.copy()
    sys.path = [os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    schemas = importlib.import_module("app.schemas")
    delivery = importlib.import_module("app.delivery")
    return schemas, delivery, original_path


def _request(DeliveryRequest, **overrides):
    payload = {
        "alert_event_id": 1,
        "raw_bar_id": 77,
        "session_day": date(2026, 3, 24),
        "instrument": "MES",
        "strategy": "CRT-P8b",
        "strategy_name": "CRT-P8b",
        "alert_id": "crt-1",
        "alert_text": "crt fired",
        "provisional": True,
        "direction": "SHORT",
        "entry": Decimal("100"),
        "stop": Decimal("101"),
        "target": Decimal("98"),
        "qualification_basis": "entry_admitted",
        "setup_id": "crt-1",
        "surfaced_at": datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
        "source_phase": "crt_entry_admitted_waiting_progress",
        "decision_payload": {},
    }
    payload.update(overrides)
    return DeliveryRequest(**payload)


def test_delivery_request_rejects_missing_required_field(monkeypatch):
    schemas, _, original_path = _load_alerter(monkeypatch)
    try:
        with pytest.raises(Exception):
            _request(schemas.DeliveryRequest, alert_id=None)
    finally:
        _reset_app_modules()
        sys.path = original_path


def test_crt_message_contains_required_payload_and_provisional_label(monkeypatch):
    schemas, delivery, original_path = _load_alerter(monkeypatch)
    try:
        message = delivery.format_telegram_message(_request(schemas.DeliveryRequest))
        assert "CRT-P8b alert" in message
        assert "provisional=true" in message
        assert "instrument=MES" in message
        assert "direction=SHORT" in message
        assert "entry=100" in message
        assert "stop=101" in message
        assert "target=98" in message
        assert "alert_id=crt-1" in message
    finally:
        _reset_app_modules()
        sys.path = original_path
