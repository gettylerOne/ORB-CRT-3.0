from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict


class OrbDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_name: str
    phase: str
    fired: bool
    decision_payload: dict[str, Any]
    created_at: datetime


class PersistedStrategyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_decision_id: int


class OrbDecisionView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_name: str
    phase: str
    fired: bool
    action: str | None = None
    grade: str | None = None
    direction: str | None = None
    reasons: list[str] = []
    legacy_phase: str
    or_high: Decimal | None = None
    or_low: Decimal | None = None
    or_width: Decimal | None = None
