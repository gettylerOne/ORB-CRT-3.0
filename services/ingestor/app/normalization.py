from datetime import datetime
from datetime import timezone
from hashlib import sha256

from app.schemas import IncomingBarPayload
from app.schemas import NormalizedBar


def normalize_bar_payload(payload: IncomingBarPayload) -> NormalizedBar:
    content_hash = sha256(
        "|".join(
            [
                payload.instrument,
                payload.ts.isoformat(),
                str(payload.open),
                str(payload.high),
                str(payload.low),
                str(payload.close),
                str(payload.vwap),
                str(payload.major_news),
            ]
        ).encode("utf-8")
    ).hexdigest()

    return NormalizedBar(
        instrument=payload.instrument,
        ts=payload.ts,
        open=payload.open,
        high=payload.high,
        low=payload.low,
        close=payload.close,
        vwap=payload.vwap,
        major_news=payload.major_news,
        ingest_metadata={"content_hash": content_hash},
        created_at=datetime.now(timezone.utc),
    )
