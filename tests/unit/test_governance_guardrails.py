"""
Governance guardrail tests for Phase 13 (v1.1 operationalization).

These tests explicitly name and protect the fixed governance invariants:
  - ORB-first: ORB always has lower precedence number (higher priority) than CRT
  - CRT-secondary: CRT cannot surface when the eligible_trade_window is closed,
    even if the CRT engine internally fired
  - First CRT alert timing: the router correctly labels CRT-only surfacing
  - No blending: ORB and CRT surface as independent strategy signals with stable precedence

These complement the existing authority contract and router tests by explicitly
testing the edge case where the CRT engine fires but the routing boundary must
block surface.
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

_LOCAL_TS = datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO)
_SESSION_DAY = date(2026, 3, 24)


def _payload() -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=99,
        instrument="MES",
        ts=datetime(2026, 3, 24, 13, 50, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        vwap=Decimal("100"),
        major_news=False,
    )


def _classification(*, eligible: bool, in_or_window: bool = False) -> SessionClassification:
    phase = "eligible_trade_window" if eligible else ("or_window" if in_or_window else "outside_trade_window")
    return SessionClassification(
        session_day=_SESSION_DAY,
        local_ts=_LOCAL_TS,
        in_or_window=in_or_window,
        eligible_trade_window=eligible,
        bar_closed=True,
        session_phase=phase,
        suppression_reason=None if eligible else phase,
    )


def _orb(*, fired: bool) -> OrbDecision:
    return OrbDecision(
        strategy_name="ORB",
        phase="watch_long_retest" if fired else "orb_wait",
        fired=fired,
        decision_payload={
            "decision": {"action": "LONG", "direction": "LONG", "reasons": ["orb"]},
            "raw_result": {"alert_id": "orb-99", "alert": "orb", "or_high": 101, "or_low": 99},
        },
        created_at=_LOCAL_TS,
    )


def _crt(*, fired: bool) -> CrtDecision:
    return CrtDecision(
        strategy_name="CRT-P8b",
        phase="crt_entry_admitted_waiting_progress" if fired else "crt_trigger_not_ready",
        fired=fired,
        decision_payload={
            "decision": {"direction": "SHORT", "reasons": ["entry_admitted"], "provisional": True},
            "raw_result": {
                "entry_price": 100,
                "stop_price": 101,
                "target_price": 98,
                "qualified_by": "entry_admitted",
            },
        },
        created_at=_LOCAL_TS,
        alert_id="crt-99" if fired else None,
        alert_text="crt" if fired else None,
    )


# ─── Governance invariant 1: ORB always has lower precedence number than CRT ───

def test_orb_precedence_lower_than_crt_when_both_fire():
    """ORB=1, CRT=2 — ORB surfaces first, CRT is secondary."""
    decision = StrategyRouter().route(_payload(), _classification(eligible=True), _orb(fired=True), _crt(fired=True))
    strategies = [a.strategy for a in decision.surfaced_alerts]
    precedences = [a.precedence for a in decision.surfaced_alerts]
    assert strategies == ["ORB", "CRT-P8b"], "ORB must appear before CRT-P8b in surfaced alerts"
    assert precedences == [1, 2], "ORB precedence must be 1, CRT-P8b precedence must be 2"


def test_crt_surfaces_alone_with_correct_precedence_2():
    """CRT fires alone (ORB did not fire) — CRT still gets precedence=2 and route_phase=crt_alert_fired."""
    decision = StrategyRouter().route(_payload(), _classification(eligible=True), _orb(fired=False), _crt(fired=True))
    assert len(decision.surfaced_alerts) == 1
    assert decision.surfaced_alerts[0].strategy == "CRT-P8b"
    assert decision.surfaced_alerts[0].precedence == 2
    assert decision.route_phase == "crt_alert_fired"


# ─── Governance invariant 2: CRT cannot surface outside the eligible window ───

def test_crt_blocked_by_router_outside_eligible_window_even_when_engine_fired():
    """
    Critical boundary test: the CRT engine may have internally fired, but if
    eligible_trade_window=False the router MUST NOT surface the alert.
    This guards against main.py routing logic silently loosening this boundary.
    """
    decision = StrategyRouter().route(
        _payload(),
        _classification(eligible=False, in_or_window=False),
        _orb(fired=False),
        _crt(fired=True),  # engine fired — router must still block it
    )
    assert decision.crt_eligible is False
    assert len(decision.surfaced_alerts) == 0
    assert decision.route_phase == "outside_eligible_trade_window"


def test_crt_blocked_by_router_in_or_window_even_when_engine_fired():
    """
    CRT is also blocked during the OR window itself.
    Even if the CRT engine fires, the router must not surface it while
    eligible_trade_window=False (which is always true during the OR window).
    """
    decision = StrategyRouter().route(
        _payload(),
        _classification(eligible=False, in_or_window=True),
        _orb(fired=False),
        _crt(fired=True),  # engine fired — router must still block it
    )
    assert decision.crt_eligible is False
    assert len(decision.surfaced_alerts) == 0
    assert decision.route_phase == "outside_eligible_trade_window"


def test_orb_blocked_outside_eligible_window_even_when_engine_fired():
    """ORB is also blocked outside the eligible window — mirrors the CRT test."""
    decision = StrategyRouter().route(
        _payload(),
        _classification(eligible=False),
        _orb(fired=True),  # engine fired — router must still block it
        _crt(fired=False),
    )
    assert decision.orb_eligible is False
    assert len(decision.surfaced_alerts) == 0
    assert decision.route_phase == "outside_eligible_trade_window"


# ─── Governance invariant 3: no blending — strategies remain independent signals ───

def test_no_blending_strategies_are_independent_signals():
    """
    When both ORB and CRT fire, they surface as separate signals with distinct
    strategy names. The router must not merge or blend them into a single alert.
    """
    decision = StrategyRouter().route(_payload(), _classification(eligible=True), _orb(fired=True), _crt(fired=True))
    assert len(decision.surfaced_alerts) == 2
    assert decision.surfaced_alerts[0].strategy == "ORB"
    assert decision.surfaced_alerts[1].strategy == "CRT-P8b"
    # independent alert_ids — no shared identity
    assert decision.surfaced_alerts[0].alert_id != decision.surfaced_alerts[1].alert_id
