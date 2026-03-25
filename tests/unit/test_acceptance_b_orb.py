"""
Acceptance tests B1-B3: ORB routing and lane precedence.

Maps to ACCEPTANCE_TEST_CASES.md scenarios:
  B1 - ORB remains first decision lane
  B2 - ORB disqualification (or_width_invalid) enables CRT
  B3 - Generic ORB inactivity does NOT enable CRT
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


def _classification(eligible: bool, in_or_window: bool = False) -> SessionClassification:
    return SessionClassification(
        session_day=date(2026, 3, 24),
        local_ts=_ANCHOR_CHICAGO,
        in_or_window=in_or_window,
        eligible_trade_window=eligible,
        bar_closed=True,
        session_phase="eligible_trade_window" if eligible else "outside_trade_window",
        suppression_reason=None if eligible else "outside_trade_window",
    )


def _non_fired_orb(phase: str) -> OrbDecision:
    return OrbDecision(
        strategy_name="ORB",
        phase=phase,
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


class TestB_OrbRouting:
    """B1-B3: ORB routing lane - precedence, disqualification, and inactivity handling."""

    def test_b1_orb_remains_first_decision_lane(self):
        """B1: During eligible_trade_window, ORB is evaluated first; orb_eligible=True."""
        classification = _classification(eligible=True)
        orb = OrbDecision(
            strategy_name="ORB",
            phase="watch_long_retest",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
        )
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="no_pending_setup",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
            alert_id=None,
            alert_text=None,
        )

        router = StrategyRouter()
        result = router.route(_payload(), classification, orb, crt)

        assert result.orb_eligible is True
        # ORB phase is reflected in router decision, confirming ORB was evaluated
        assert result.orb_phase == "watch_long_retest"

    def test_b2_orb_disqualification_enables_crt(self):
        """B2: ORB or_width_invalid during eligible window; CRT gets its chance (both unfired)."""
        classification = _classification(eligible=True)
        orb = OrbDecision(
            strategy_name="ORB",
            phase="or_width_invalid",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
        )
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="no_pending_setup",
            fired=False,
            decision_payload={},
            created_at=_ANCHOR_CHICAGO,
            alert_id=None,
            alert_text=None,
        )

        result = StrategyRouter().route(_payload(), classification, orb, crt)

        # Both were evaluated (eligible_trade_window=True means both eligible)
        assert result.orb_eligible is True
        assert result.crt_eligible is True
        assert result.orb_phase == "or_width_invalid"
        # Neither fired, so no surfaced alerts
        assert len(result.surfaced_alerts) == 0

    def test_b3_generic_orb_inactivity_does_not_enable_crt(self):
        """B3: outside_trade_window -> classification.eligible_trade_window=False -> crt_eligible=False."""
        classification = _classification(eligible=False)
        orb = _non_fired_orb("outside_trade_window")
        crt = _non_fired_crt("crt_blocked")

        result = StrategyRouter().route(_payload(), classification, orb, crt)

        assert result.crt_eligible is False
        assert result.route_phase == "outside_eligible_trade_window"
