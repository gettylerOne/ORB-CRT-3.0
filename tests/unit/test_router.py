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


def _payload() -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=12,
        instrument="MES",
        ts=datetime(2026, 3, 24, 13, 50, tzinfo=UTC),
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
        local_ts=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
        in_or_window=in_or_window,
        eligible_trade_window=eligible,
        bar_closed=True,
        session_phase="eligible_trade_window" if eligible else "outside_trade_window",
        suppression_reason=None if eligible else "outside_trade_window",
    )


def _orb(fired: bool) -> OrbDecision:
    return OrbDecision(
        strategy_name="ORB",
        phase="watch_long_retest",
        fired=fired,
        decision_payload={
            "decision": {"action": "LONG", "direction": "LONG", "reasons": ["orb"]},
            "raw_result": {"alert_id": "orb-1", "alert": "orb", "or_high": 101, "or_low": 99},
        },
        created_at=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
    )


def _crt(fired: bool) -> CrtDecision:
    return CrtDecision(
        strategy_name="CRT-P8b",
        phase="crt_entry_admitted_waiting_progress" if fired else "crt_trigger_not_ready",
        fired=fired,
        decision_payload={
            "decision": {"direction": "SHORT", "reasons": ["entry_admitted"], "provisional": True},
            "raw_result": {"entry_price": 100, "stop_price": 101, "target_price": 98, "qualified_by": "entry_admitted"},
        },
        created_at=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
        alert_id="crt-1" if fired else None,
        alert_text="crt" if fired else None,
    )


def test_router_blocks_both_strategies_off_hours():
    decision = StrategyRouter().route(_payload(), _classification(False), _orb(False), _crt(False))
    assert decision.orb_eligible is False
    assert decision.crt_eligible is False
    assert decision.route_phase == "outside_eligible_trade_window"


def test_router_surfaces_orb_first_then_crt_in_parallel_window():
    decision = StrategyRouter().route(_payload(), _classification(True), _orb(True), _crt(True))
    assert decision.route_phase == "orb_and_crt_alerts_fired"
    assert [alert.strategy for alert in decision.surfaced_alerts] == ["ORB", "CRT-P8b"]
    assert [alert.precedence for alert in decision.surfaced_alerts] == [1, 2]
