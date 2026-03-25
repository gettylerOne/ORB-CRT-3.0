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
        raw_bar_id=1,
        instrument="MES",
        ts=datetime(2026, 3, 24, 13, 50, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        vwap=Decimal("100"),
        major_news=False,
    )


def _classification(session_phase: str, *, in_or_window: bool, eligible: bool) -> SessionClassification:
    local_ts = datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO)
    return SessionClassification(
        session_day=date(2026, 3, 24),
        local_ts=local_ts,
        in_or_window=in_or_window,
        eligible_trade_window=eligible,
        bar_closed=True,
        session_phase=session_phase,
        suppression_reason=None if eligible or in_or_window else "outside_trade_window",
    )


def _orb_decision(*, fired: bool) -> OrbDecision:
    payload = {
        "decision": {"action": "LONG", "direction": "LONG", "reasons": ["orb"]},
        "raw_result": {"alert_id": "orb-1", "alert": "orb fired", "or_high": 101, "or_low": 99},
    }
    return OrbDecision(
        strategy_name="ORB",
        phase="watch_long_retest",
        fired=fired,
        decision_payload=payload,
        created_at=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
    )


def _crt_decision(*, fired: bool) -> CrtDecision:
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
        created_at=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
        alert_id="crt-1" if fired else None,
        alert_text="crt fired" if fired else None,
    )


def test_parallel_router_policy_off_hours_blocks_crt():
    decision = StrategyRouter().route(
        _payload(),
        _classification("outside_trade_window", in_or_window=False, eligible=False),
        _orb_decision(fired=False),
        _crt_decision(fired=False),
    )

    assert decision.orb_eligible is False
    assert decision.crt_eligible is False
    assert decision.route_phase == "outside_eligible_trade_window"


def test_parallel_router_policy_or_window_blocks_crt():
    decision = StrategyRouter().route(
        _payload(),
        _classification("or_window", in_or_window=True, eligible=False),
        _orb_decision(fired=False),
        _crt_decision(fired=False),
    )

    assert decision.orb_eligible is False
    assert decision.crt_eligible is False
    assert decision.route_phase == "outside_eligible_trade_window"


def test_parallel_router_policy_preserves_parallel_eligibility_and_precedence():
    decision = StrategyRouter().route(
        _payload(),
        _classification("eligible_trade_window", in_or_window=False, eligible=True),
        _orb_decision(fired=True),
        _crt_decision(fired=True),
    )

    assert decision.orb_eligible is True
    assert decision.crt_eligible is True
    assert decision.route_phase == "orb_and_crt_alerts_fired"
    assert [alert.strategy for alert in decision.surfaced_alerts] == ["ORB", "CRT-P8b"]
    assert [alert.precedence for alert in decision.surfaced_alerts] == [1, 2]
