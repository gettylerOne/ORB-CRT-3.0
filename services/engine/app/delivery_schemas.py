from datetime import date
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict


class DeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_event_id: int
    raw_bar_id: int
    session_day: date
    instrument: str
    strategy: str
    strategy_name: str
    alert_id: str
    alert_text: str
    provisional: bool
    direction: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    qualification_basis: str | None = None
    setup_id: str
    surfaced_at: datetime
    source_phase: str
    decision_payload: dict[str, Any]


class DeliveryForwardResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_event_id: int
    delivery_attempt_id: int | None = None
    delivery_status: str
    attempt_number: int
