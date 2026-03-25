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


class DeliveryBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alerts: list[DeliveryRequest]


class DeliveryAttemptResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_number: int
    delivery_status: str
    provider_response: dict[str, Any] | None = None


class PersistedDeliveryAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_event_id: int
    delivery_attempt_id: int
    attempt_number: int
    delivery_status: str
