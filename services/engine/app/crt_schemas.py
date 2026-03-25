from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict


class CrtDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_name: str
    phase: str
    fired: bool
    decision_payload: dict[str, Any]
    created_at: datetime
    alert_id: str | None = None
    alert_text: str | None = None


class CrtDecisionView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_name: str
    phase: str
    fired: bool
    alert_id: str | None = None
    direction: str | None = None
    reasons: list[str] = []
    provisional: bool = True
    entry_price: Decimal | None = None
    stop_price: Decimal | None = None
    target_price: Decimal | None = None


class PersistedStrategyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_decision_id: int
