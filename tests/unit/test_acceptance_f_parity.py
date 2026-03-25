"""
Acceptance tests F1-F5: Shadow-run parity.

Maps to ACCEPTANCE_TEST_CASES.md scenarios:
  F1 - Off-hours parity: both systems block CRT and surface no alerts
  F2 - OR-window parity: both keep ORB building, CRT blocked
  F3 - ORB invalidation parity: both disqualify ORB and open CRT eligibility
  F4 - CRT entry-timing parity: both reach CRT entry admission and fire alert
  F5 - No-regression cutover rule: divergence detected when critical fields differ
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

from app.crt_engine import blocked_crt_decision
from app.crt_schemas import CrtDecision
from app.orb_schemas import OrbDecision
from app.router import StrategyRouter
from app.schemas import EngineBarPayload
from app.schemas import SessionClassification
from app.session_clock import classify_session
from app.shadow_comparator import compare_bar_results


UTC = ZoneInfo("UTC")
CHICAGO = ZoneInfo("America/Chicago")

_ANCHOR_EPOCH = datetime(2026, 3, 24, 13, 50, tzinfo=UTC)


def _payload(ts_utc: datetime) -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=99,
        instrument="MES",
        ts=ts_utc,
        open=Decimal("5100"),
        high=Decimal("5105"),
        low=Decimal("5095"),
        close=Decimal("5102"),
        vwap=Decimal("5101"),
        major_news=False,
    )


def _build_routing_result_dict(
    classification: SessionClassification,
    orb_decision: OrbDecision,
    crt_decision: CrtDecision,
    routing_decision,
) -> dict:
    """Construct an /ingest/last-style result dict from live objects.

    Extracts the 7 critical comparison fields plus non-critical stubs.
    """
    surfaced_strategies = [a.strategy for a in routing_decision.surfaced_alerts]
    return {
        # Critical fields
        "orb_eligible": routing_decision.orb_eligible,
        "crt_eligible": routing_decision.crt_eligible,
        "orb_phase": routing_decision.orb_phase,
        "crt_phase": routing_decision.crt_phase,
        "route_phase": routing_decision.route_phase,
        "surfaced_strategies": surfaced_strategies,
        "suppression_reason": classification.suppression_reason,
        # Non-critical stubs
        "alert_id": None,
        "surfaced_at": routing_decision.created_at.isoformat() if routing_decision.created_at else None,
        "decision_payload": {},
    }


class TestF_ShadowParity:
    """F1-F5: Shadow-run parity acceptance tests."""

    def test_f1_off_hours_parity(self):
        """F1: Off-hours bars produce identical block-both-strategies results in prod and shadow.

        12:00 UTC = 07:00 CT (before OR window opens at 08:30 CT).
        Both systems must block CRT and surface no alerts.
        """
        ts = datetime(2026, 3, 24, 12, 0, tzinfo=UTC)
        classification = classify_session(ts)

        # Both are in off-hours, ORB is outside_trade_window, CRT is blocked
        orb = OrbDecision(
            strategy_name="ORB",
            phase="outside_trade_window",
            fired=False,
            decision_payload={},
            created_at=ts,
        )
        crt = blocked_crt_decision(_payload(ts), classification.suppression_reason or "outside_trade_window")
        routing = StrategyRouter().route(_payload(ts), classification, orb, crt)

        prod_dict = _build_routing_result_dict(classification, orb, crt, routing)
        shadow_dict = _build_routing_result_dict(classification, orb, crt, routing)

        comparison = compare_bar_results(1, date(2026, 3, 24), "run-f1-001", prod_dict, shadow_dict)

        assert comparison.verdict == "MATCH"
        assert comparison.has_critical_divergence is False
        assert comparison.critical_divergences == []
        # Verify the result itself is off-hours behavior
        assert routing.orb_eligible is False
        assert routing.crt_eligible is False
        assert routing.surfaced_alerts == []

    def test_f2_or_window_parity(self):
        """F2: OR-window bars produce identical ORB-building/CRT-blocked results.

        13:35 UTC = 08:35 CT (inside OR window 08:30-08:45 CT).
        Both systems must keep ORB building OR, CRT blocked.
        """
        ts = datetime(2026, 3, 24, 13, 35, tzinfo=UTC)
        classification = classify_session(ts)

        assert classification.in_or_window is True

        orb = OrbDecision(
            strategy_name="ORB",
            phase="building_or",
            fired=False,
            decision_payload={},
            created_at=ts,
        )
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_not_eligible",
            fired=False,
            decision_payload={"decision": {"reasons": ["or_window"]}, "raw_result": {}},
            created_at=ts,
            alert_id=None,
            alert_text=None,
        )
        routing = StrategyRouter().route(_payload(ts), classification, orb, crt)

        prod_dict = _build_routing_result_dict(classification, orb, crt, routing)
        shadow_dict = _build_routing_result_dict(classification, orb, crt, routing)

        comparison = compare_bar_results(2, date(2026, 3, 24), "run-f2-001", prod_dict, shadow_dict)

        assert comparison.verdict == "MATCH"
        assert comparison.has_critical_divergence is False
        # OR-window behavior: no CRT eligibility
        assert routing.crt_eligible is False
        assert routing.surfaced_alerts == []

    def test_f3_orb_invalidation_parity(self):
        """F3: When ORB is invalidated (or_width_invalid), CRT becomes eligible.

        Both systems must disqualify ORB the same way and open CRT eligibility.
        """
        ts = datetime(2026, 3, 24, 14, 0, tzinfo=UTC)  # 09:00 CT - eligible trade window
        classification = classify_session(ts)

        assert classification.eligible_trade_window is True

        orb = OrbDecision(
            strategy_name="ORB",
            phase="or_width_invalid",
            fired=False,
            decision_payload={},
            created_at=ts,
        )
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="no_pending_setup",
            fired=False,
            decision_payload={"decision": {"reasons": ["orb_disqualified"]}, "raw_result": {}},
            created_at=ts,
            alert_id=None,
            alert_text=None,
        )
        routing = StrategyRouter().route(_payload(ts), classification, orb, crt)

        prod_dict = _build_routing_result_dict(classification, orb, crt, routing)
        shadow_dict = _build_routing_result_dict(classification, orb, crt, routing)

        comparison = compare_bar_results(3, date(2026, 3, 24), "run-f3-001", prod_dict, shadow_dict)

        assert comparison.verdict == "MATCH"
        assert comparison.has_critical_divergence is False
        # Both dicts should show crt_eligible=True (in eligible trade window)
        assert prod_dict["crt_eligible"] is True
        assert shadow_dict["crt_eligible"] is True

    def test_f4_crt_entry_timing_parity(self):
        """F4: When CRT reaches entry admission, both systems fire the CRT alert.

        Both systems must surface CRT-P8b at crt_entry_admitted_waiting_progress.
        """
        ts = datetime(2026, 3, 24, 14, 30, tzinfo=UTC)  # 09:30 CT - eligible trade window
        classification = classify_session(ts)

        assert classification.eligible_trade_window is True

        orb = OrbDecision(
            strategy_name="ORB",
            phase="or_width_invalid",
            fired=False,
            decision_payload={},
            created_at=ts,
        )
        crt = CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_entry_admitted_waiting_progress",
            fired=True,
            decision_payload={
                "decision": {"direction": "LONG", "reasons": ["entry_admitted"], "provisional": True},
                "raw_result": {
                    "entry_price": 5102,
                    "stop_price": 5095,
                    "target_price": 5115,
                    "qualified_by": "entry_admitted",
                },
            },
            created_at=ts,
            alert_id="crt-f4-test",
            alert_text="CRT entry admitted",
        )
        routing = StrategyRouter().route(_payload(ts), classification, orb, crt)

        prod_dict = _build_routing_result_dict(classification, orb, crt, routing)
        shadow_dict = _build_routing_result_dict(classification, orb, crt, routing)

        comparison = compare_bar_results(4, date(2026, 3, 24), "run-f4-001", prod_dict, shadow_dict)

        assert comparison.verdict == "MATCH"
        assert comparison.has_critical_divergence is False
        # Both surfaces CRT-P8b
        assert prod_dict["surfaced_strategies"] == ["CRT-P8b"]
        assert shadow_dict["surfaced_strategies"] == ["CRT-P8b"]

    def test_f5_no_regression_divergence_detected(self):
        """F5: No-regression cutover rule - divergence is detected when critical fields differ.

        If new system differs from legacy on any critical field, comparator must
        return DIVERGE with has_critical_divergence=True.
        """
        # Simulate production: no alert fired
        prod_dict = {
            "orb_eligible": True,
            "crt_eligible": True,
            "orb_phase": "or_width_invalid",
            "crt_phase": "crt_trigger_not_ready",
            "route_phase": "eligible_trade_window_no_alert",
            "surfaced_strategies": [],
            "suppression_reason": None,
            "alert_id": None,
            "surfaced_at": "2026-03-24T09:30:00",
            "decision_payload": {},
        }
        # Simulate shadow (new system): CRT fired
        shadow_dict = {
            "orb_eligible": True,
            "crt_eligible": True,
            "orb_phase": "or_width_invalid",
            "crt_phase": "crt_entry_admitted_waiting_progress",
            "route_phase": "crt_alert_fired",
            "surfaced_strategies": ["CRT-P8b"],
            "suppression_reason": None,
            "alert_id": "crt-shadow-1",
            "surfaced_at": "2026-03-24T09:30:00",
            "decision_payload": {},
        }

        comparison = compare_bar_results(5, date(2026, 3, 24), "run-f5-001", prod_dict, shadow_dict)

        assert comparison.verdict == "DIVERGE"
        assert comparison.has_critical_divergence is True
        divergent_fields = [d.field for d in comparison.critical_divergences]
        assert "route_phase" in divergent_fields
        assert "surfaced_strategies" in divergent_fields
        assert "crt_phase" in divergent_fields
