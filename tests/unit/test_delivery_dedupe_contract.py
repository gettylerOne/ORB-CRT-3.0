import os
import sys


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, WORKSPACE_ROOT)

from services.shared.db.models import AlertEvent


def test_alert_event_has_structural_dedupe_guarantee():
    unique_names = {constraint.name for constraint in AlertEvent.__table__.constraints}
    assert "uq_alert_events_dedupe_key" in unique_names


def test_env_contract_exposes_telegram_and_alerter_settings():
    with open(os.path.join(WORKSPACE_ROOT, ".env.example"), "r", encoding="utf-8") as handle:
        env_text = handle.read()
    assert "ALERTER_BASE_URL" in env_text
    assert "TELEGRAM_MODE" in env_text
    assert "TELEGRAM_BOT_TOKEN" in env_text
    assert "WORKER_MAX_RETRIES" in env_text
