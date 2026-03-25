from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict


class SurfacedAlert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy: str
    strategy_name: str
    alert_id: str
    alert_text: str
    provisional: bool
    precedence: int
    direction: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    qualification_basis: str | None = None
    setup_id: str
    surfaced_at: datetime
    source_phase: str
    decision_payload: dict[str, Any]


class RouterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    orb_eligible: bool
    crt_eligible: bool
    orb_phase: str
    crt_phase: str
    route_phase: str
    surfaced_alerts: list[SurfacedAlert]
    created_at: datetime


class PersistedRoutingOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    routing_outcome_id: int


class PersistedAlertEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_event_id: int
