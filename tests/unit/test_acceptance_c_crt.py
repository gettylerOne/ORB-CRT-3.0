"""
Acceptance tests C1-C5: CRT progression through states.

Maps to ACCEPTANCE_TEST_CASES.md scenarios:
  C1 - no_pending_setup produces no alert
  C2 - Intermediate states produce no premature alert
  C3 - Entry admission fires the first (and only) initial alert
  C4 - Later progress states do not generate a second alert
  C5 - No duplicate CRT alert spam across bars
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


def _non_fired_orb_disqualified() -> OrbDecision:
    """ORB has reached or_width_invalid - disqualified, not generically inactive."""
    return OrbDecision(
        strategy_name="ORB",
        phase="or_width_invalid",
        fired=False,
        decision_payload={},
        created_at=_ANCHOR_CHICAGO,
    )


def _non_fired_crt(phase: str) -> CrtDecision:
    return CrtDecision(
        strategy_name="CRT-P8b",
        phase=phase,
        fired=False,
        decision_payload={},
        created_at=_ANCHOR_CHICAGO,
        alert_id=None,
        alert_text=None,
    )


class TestC_CrtProgression:
    """C1-C5: CRT lifecycle - no setup, intermediate states, entry admission, later states, dedupe."""

    def test_c1_no_setup_produces_no_alert(self):
        """C1: CRT eligible but no_pending_setup -> zero surfaced alerts."""
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="no_pending_setup",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
            alert_id=None,
            alert_text=None,
        )
        result = StrategyRouter().route(
            _payload(), _eligible_classification(), _non_fired_orb_disqualified(), crt
        )
        assert len(result.surfaced_alerts) == 0

    def test_c2_intermediate_states_produce_no_alert(self):
        """C2: Non-actionable intermediate CRT phases produce no premature alert."""
        intermediate_phases = [
            "waiting_after_setup",
            "crt_trigger_not_ready",
            "crt_close_location_failed",
        ]
        for phase in intermediate_phases:
            crt = CrtDecision(
                strategy_name="CRT-P8b",
                phase=phase,
                fired=False,
                decision_payload={},
                created_at=_ANCHOR_CHICAGO,
                alert_id=None,
                alert_text=None,
            )
            result = StrategyRouter().route(
                _payload(), _eligible_classification(), _non_fired_orb_disqualified(), crt
            )
            assert len(result.surfaced_alerts) == 0, (
                f"Expected 0 surfaced alerts for phase={phase!r}, got {len(result.surfaced_alerts)}"
            )

    def test_c3_entry_admission_fires_first_alert(self):
        """C3: crt_entry_admitted_waiting_progress + fired=True -> exactly one CRT alert, provisional."""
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
        assert alert.strategy == "CRT-P8b"
        assert alert.provisional is True
        assert alert.direction == "LONG"

    def test_c4_later_states_no_second_alert(self):
        """C4: Post-alert progress states (target reached, progress checkpoint, failure) produce zero alerts."""
        later_phases = [
            "crt_target_reached_after_alert",
            "crt_progress_checkpoint_reached_after_alert",
            "crt_progress_checkpoint_failed",
        ]
        for phase in later_phases:
            crt = CrtDecision(
                strategy_name="CRT-P8b",
                phase=phase,
                fired=False,
                decision_payload={},
                created_at=_ANCHOR_CHICAGO,
                alert_id=None,
                alert_text=None,
            )
            result = StrategyRouter().route(
                _payload(), _eligible_classification(), _non_fired_orb_disqualified(), crt
            )
            assert len(result.surfaced_alerts) == 0, (
                f"Expected 0 surfaced alerts for later phase={phase!r}, got {len(result.surfaced_alerts)}"
            )

    def test_c5_no_duplicate_first_alert(self):
        """C5: CRT fires once at entry admission; subsequent bars with fired=False produce no second alert."""
        # First bar: CRT reaches entry_admitted and fires
        crt_first = CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_entry_admitted_waiting_progress",
            fired=True,
            decision_payload={
                "raw_result": {
                    "entry_price": "100.5",
                    "stop_price": "99.0",
                    "target_price": "102.0",
                    "qualified_by": "entry_admitted",
                },
                "decision": {"direction": "LONG"},
            },
            created_at=_ANCHOR_CHICAGO,
            alert_id="crt-dedupe-001",
            alert_text="CRT LONG entry admitted",
        )
        result_first = StrategyRouter().route(
            _payload(), _eligible_classification(), _non_fired_orb_disqualified(), crt_first
        )
        assert len(result_first.surfaced_alerts) == 1

        # Second bar: same setup continues but CRT engine sets fired=False (already alerted)
        crt_second = CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_progress_checkpoint_reached_after_alert",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
            alert_id=None,
            alert_text=None,
        )
        result_second = StrategyRouter().route(
            _payload(), _eligible_classification(), _non_fired_orb_disqualified(), crt_second
        )
        assert len(result_second.surfaced_alerts) == 0
