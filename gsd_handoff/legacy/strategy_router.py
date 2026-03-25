from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class RouterDecision:
    orb_eligible: bool
    crt_eligible: bool
    route_phase: str
    surfaced_alerts: list[dict[str, Any]] = field(default_factory=list)


class StrategyRouter:
    def route(self, session: dict[str, Any], orb_event, crt_event) -> RouterDecision:
        in_active_trade_window = bool(session.get("eligible_trade_window", False))
        orb_eligible = in_active_trade_window
        crt_eligible = in_active_trade_window

        surfaced_alerts: list[dict[str, Any]] = []
        if orb_eligible and orb_event.fired:
            surfaced_alerts.append(
                {
                    "strategy": orb_event.strategy,
                    "alert_id": orb_event.alert_id,
                    "alert_text": orb_event.alert_text,
                    "decision": orb_event.decision,
                    "provisional": False,
                    "precedence": 1,
                }
            )
        if crt_eligible and crt_event and crt_event.fired:
            surfaced_alerts.append(
                {
                    "strategy": crt_event.strategy,
                    "alert_id": crt_event.alert_id,
                    "alert_text": crt_event.alert_text,
                    "decision": crt_event.decision,
                    "provisional": True,
                    "precedence": 2,
                }
            )

        if len(surfaced_alerts) == 2:
            route_phase = "orb_and_crt_alerts_fired"
        elif surfaced_alerts:
            route_phase = "orb_alert_fired" if surfaced_alerts[0]["strategy"] == "V3_ORW30 / ORB" else "crt_alert_fired"
        elif in_active_trade_window:
            route_phase = "eligible_trade_window_no_alert"
        else:
            route_phase = "outside_eligible_trade_window"

        return RouterDecision(
            orb_eligible=orb_eligible,
            crt_eligible=crt_eligible,
            route_phase=route_phase,
            surfaced_alerts=surfaced_alerts,
        )
