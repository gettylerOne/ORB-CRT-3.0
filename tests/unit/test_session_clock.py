from datetime import datetime
import os
import sys
from zoneinfo import ZoneInfo


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.session_clock import classify_session


UTC = ZoneInfo("UTC")


def test_or_window_boundary_is_classified_correctly():
    classification = classify_session(datetime(2026, 3, 24, 13, 30, tzinfo=UTC))

    assert classification.session_day.isoformat() == "2026-03-24"
    assert classification.local_ts.isoformat().startswith("2026-03-24T08:30:00")
    assert classification.in_or_window is True
    assert classification.eligible_trade_window is False
    assert classification.session_phase == "or_window"
    assert classification.suppression_reason is None


def test_trade_window_boundary_is_classified_correctly():
    classification = classify_session(datetime(2026, 3, 24, 13, 45, tzinfo=UTC))

    assert classification.in_or_window is False
    assert classification.eligible_trade_window is True
    assert classification.session_phase == "eligible_trade_window"
    assert classification.suppression_reason is None


def test_off_hours_boundary_is_suppressed():
    classification = classify_session(datetime(2026, 3, 24, 15, 30, tzinfo=UTC))

    assert classification.in_or_window is False
    assert classification.eligible_trade_window is False
    assert classification.session_phase == "outside_trade_window"
    assert classification.suppression_reason == "outside_trade_window"
