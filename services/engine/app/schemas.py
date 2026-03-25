from datetime import date
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel
from pydantic import ConfigDict


class EngineBarPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_bar_id: int
    instrument: str
    ts: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    vwap: Decimal
    major_news: bool


class SessionClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_day: date
    local_ts: datetime
    in_or_window: bool
    eligible_trade_window: bool
    bar_closed: bool
    session_phase: str
    suppression_reason: str | None = None


class PersistedSessionSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_snapshot_id: int
