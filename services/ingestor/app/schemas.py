from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field


class IncomingBarPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instrument: str = Field(min_length=1, max_length=32)
    ts: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    vwap: Decimal
    major_news: bool


class NormalizedBar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instrument: str
    ts: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    vwap: Decimal
    major_news: bool
    ingest_metadata: dict
    created_at: datetime


class ForwardBarPayload(BaseModel):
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


class TradingViewWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")  # TradingView can send extra fields

    symbol: str | None = None
    ts: str | None = None
    time: str | None = None
    open: float
    high: float
    low: float
    close: float
    vwap: float
    major_news: Any = False
