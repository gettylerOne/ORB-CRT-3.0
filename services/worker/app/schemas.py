from datetime import datetime

from pydantic import BaseModel
from pydantic import ConfigDict


class RetryCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_event_id: int
    alert_id: str
    instrument: str
    attempt_number: int
    next_attempt_at: datetime
