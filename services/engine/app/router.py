from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.crt_schemas import CrtDecision
from app.orb_schemas import OrbDecision
from app.router_schemas import RouterDecision
from app.router_schemas import SurfacedAlert
from app.schemas import EngineBarPayload
from app.schemas import SessionClassification


def _to_decimal(value: Any, fallback: Decimal) -> Decimal:
    if value is None:
        return fallback
    return Decimal(str(value))


def _orb_surfaced_alert(payload: EngineBarPayload, decision: OrbDecision, surfaced_at) -> SurfacedAlert:
    raw_result = decision.decision_payload.get("raw_result", {})
    raw_decision = decision.decision_payload.get("decision", {})
    direction = raw_decision.get("direction") or raw_decision.get("action") or "NO TRADE"
    entry = Decimal(str(payload.close))
    or_high = _to_decimal(raw_result.get("or_high"), entry)
    or_low = _to_decimal(raw_result.get("or_low"), entry)
    stop = or_low if direction == "LONG" else or_high
    target = entry
    alert_id = str(raw_result.get("alert_id") or f"orb-{payload.raw_bar_id}")
    alert_text = str(raw_result.get("alert") or f"ORB {direction} surfaced")
    reasons = raw_decision.get("reasons", [])
    return SurfacedAlert(
        strategy="ORB",
        strategy_name="ORB",
        alert_id=alert_id,
        alert_text=alert_text,
        provisional=False,
        precedence=1,
        direction=str(direction),
        entry=entry,
        stop=stop,
        target=target,
        qualification_basis="+".join(reasons) if reasons else None,
        setup_id=alert_id,
        surfaced_at=surfaced_at,
        source_phase=decision.phase,
        decision_payload=decision.decision_payload,
    )


def _crt_surfaced_alert(decision: CrtDecision, surfaced_at) -> SurfacedAlert:
    raw_result = decision.decision_payload.get("raw_result", {})
    raw_decision = decision.decision_payload.get("decision", {})
    direction = str(raw_decision.get("direction") or "UNKNOWN")
    alert_id = str(decision.alert_id or f"crt-{decision.phase}")
    return SurfacedAlert(
        strategy="CRT-P8b",
        strategy_name="CRT-P8b",
        alert_id=alert_id,
        alert_text=str(decision.alert_text or "CRT surfaced"),
        provisional=True,
        precedence=2,
        direction=direction,
        entry=_to_decimal(raw_result.get("entry_price"), Decimal("0")),
        stop=_to_decimal(raw_result.get("stop_price"), Decimal("0")),
        target=_to_decimal(raw_result.get("target_price"), Decimal("0")),
        qualification_basis=raw_result.get("qualified_by"),
        setup_id=alert_id,
        surfaced_at=surfaced_at,
        source_phase=decision.phase,
        decision_payload=decision.decision_payload,
    )


class StrategyRouter:
    def route(
        self,
        payload: EngineBarPayload,
        classification: SessionClassification,
        orb_decision: OrbDecision,
        crt_decision: CrtDecision,
    ) -> RouterDecision:
        in_active_trade_window = bool(classification.eligible_trade_window)
        orb_eligible = in_active_trade_window
        crt_eligible = in_active_trade_window

        surfaced_alerts: list[SurfacedAlert] = []
        if orb_eligible and orb_decision.fired:
            surfaced_alerts.append(_orb_surfaced_alert(payload, orb_decision, classification.local_ts))
        if crt_eligible and crt_decision.fired:
            surfaced_alerts.append(_crt_surfaced_alert(crt_decision, classification.local_ts))

        if len(surfaced_alerts) == 2:
            route_phase = "orb_and_crt_alerts_fired"
        elif surfaced_alerts:
            route_phase = "orb_alert_fired" if surfaced_alerts[0].strategy == "ORB" else "crt_alert_fired"
        elif in_active_trade_window:
            route_phase = "eligible_trade_window_no_alert"
        else:
            route_phase = "outside_eligible_trade_window"

        return RouterDecision(
            orb_eligible=orb_eligible,
            crt_eligible=crt_eligible,
            orb_phase=orb_decision.phase,
            crt_phase=crt_decision.phase,
            route_phase=route_phase,
            surfaced_alerts=surfaced_alerts,
            created_at=classification.local_ts,
        )
