"""
Acceptance tests D1-D3: Alert payload contract completeness.

Maps to ACCEPTANCE_TEST_CASES.md scenarios:
  D1 - ORB alert payload contains all required fields
  D2 - CRT alert payload contains all required fields (including provisional=True)
  D3 - When no strategy fires, Telegram has nothing to deliver (zero surfaced alerts)
"""
from datetime import date
from datetime import datetime
from decimal import Decimal
import os
import sys
from zoneinfo import ZoneInfo


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.crt_schemas import CrtDecision
from app.orb_schemas import OrbDecision
from app.router import StrategyRouter
from app.schemas import EngineBarPayload
from app.schemas import SessionClassification


CHICAGO = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")

_ANCHOR_UTC = datetime(2026, 3, 24, 13, 50, tzinfo=UTC)
_ANCHOR_CHICAGO = datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO)


def _payload() -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=12,
        instrument="MES",
        ts=_ANCHOR_UTC,
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        vwap=Decimal("100"),
        major_news=False,
    )


def _eligible_classification() -> SessionClassification:
    return SessionClassification(
        session_day=date(2026, 3, 24),
        local_ts=_ANCHOR_CHICAGO,
        in_or_window=False,
        eligible_trade_window=True,
        bar_closed=True,
        session_phase="eligible_trade_window",
        suppression_reason=None,
    )


def _non_fired_crt() -> CrtDecision:
    return CrtDecision(
        strategy_name="CRT-P8b",
        phase="no_pending_setup",
        fired=False,
        decision_payload={},
        created_at=_ANCHOR_CHICAGO,
        alert_id=None,
        alert_text=None,
    )


def _non_fired_orb_disqualified() -> OrbDecision:
    return OrbDecision(
        strategy_name="ORB",
        phase="or_width_invalid",
        fired=False,
        decision_payload={},
        created_at=_ANCHOR_CHICAGO,
    )


class TestD_AlertPayload:
    """D1-D3: Payload contract - ORB fields, CRT fields (provisional), no-fire zero delivery."""

    def test_d1_orb_alert_payload_contract(self):
        """D1: ORB surfaced alert contains strategy, direction, entry, stop, target, alert_id; provisional=False."""
        orb = OrbDecision(
            strategy_name="ORB",
            phase="long_conditions_met",
            fired=True,
            decision_payload={
                "raw_result": {
                    "alert_id": "orb-test",
                    "or_high": "101",
                    "or_low": "99",
                    "alert": "ORB LONG",
                },
                "decision": {
                    "direction": "LONG",
                    "action": "LONG",
                    "reasons": ["breakout"],
                },
            },
            created_at=_ANCHOR_CHICAGO,
        )
        result = StrategyRouter().route(_payload(), _eligible_classification(), orb, _non_fired_crt())

        assert len(result.surfaced_alerts) == 1
        alert = result.surfaced_alerts[0]

        # Required payload fields
        assert alert.strategy is not None and alert.strategy != ""
        assert alert.alert_id is not None and alert.alert_id != ""
        assert alert.direction is not None
        assert alert.entry is not None
        assert alert.stop is not None
        assert alert.target is not None
        # ORB is never provisional
        assert alert.provisional is False

    def test_d2_crt_alert_payload_contract(self):
        """D2: CRT surfaced alert contains strategy, provisional=True, direction, entry, stop, target, alert_id."""
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_entry_admitted_waiting_progress",
            fired=True,
            decision_payload={
                "raw_result": {
                    "entry_price": "100.5",
                    "stop_price": "99.0",
                    "target_price": "102.0",
                    "qualified_by": "test",
                },
                "decision": {"direction": "LONG"},
            },
            created_at=_ANCHOR_CHICAGO,
            alert_id="crt-test-001",
            alert_text="CRT LONG entry admitted",
        )
        result = StrategyRouter().route(
            _payload(), _eligible_classification(), _non_fired_orb_disqualified(), crt
        )

        assert len(result.surfaced_alerts) == 1
        alert = result.surfaced_alerts[0]

        # CRT is always provisional
        assert alert.provisional is True
        assert alert.strategy == "CRT-P8b"
        assert alert.direction is not None
        assert alert.entry is not None
        assert alert.stop is not None
        assert alert.target is not None
        assert alert.alert_id is not None

    def test_d3_telegram_is_delivery_only(self):
        """D3: When neither strategy fires, surfaced_alerts is empty -- Telegram has nothing to deliver."""
        orb = OrbDecision(
            strategy_name="ORB",
            phase="watch_long_retest",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
        )
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_trigger_not_ready",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
            alert_id=None,
            alert_text=None,
        )
        result = StrategyRouter().route(_payload(), _eligible_classification(), orb, crt)

        # No surfaced alerts means Telegram has nothing to independently create or send
        assert len(result.surfaced_alerts) == 0
