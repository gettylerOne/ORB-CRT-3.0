import re
from datetime import datetime
from datetime import timezone
from decimal import Decimal
from typing import Any

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi import Response
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.client import forward_bar_to_engine
from app.config import settings
from app.normalization import normalize_bar_payload
from app.repository import persist_market_bar
from app.schemas import ForwardBarPayload
from app.schemas import IncomingBarPayload
from app.schemas import TradingViewWebhookPayload

app = FastAPI(title=settings.service_name)


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def derive_instrument(symbol: str) -> str:
    """Strip TradingView continuous contract suffix (trailing digits + !) from symbol.
    MES1! -> MES, ES1! -> ES, NQ1! -> NQ. Plain symbols pass through unchanged.
    """
    return re.sub(r"\d+!$", "", symbol.strip())


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    try:
        engine = create_async_engine(settings.database_url)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await engine.dispose()
        return {"status": "ok"}
    except Exception:
        return Response(
            content='{"status": "error", "detail": "db unreachable"}',
            status_code=503,
            media_type="application/json",
        )


@app.post("/bars", status_code=202)
async def ingest_bar(payload: IncomingBarPayload):
    normalized_bar = normalize_bar_payload(payload)
    persisted = await persist_market_bar(settings.database_url, normalized_bar)

    if persisted.duplicate:
        return JSONResponse(
            status_code=409,
            content={
                "status": "duplicate",
                "raw_bar_id": persisted.raw_bar_id,
                "detail": "duplicate bar rejected",
            },
        )

    forward_payload = ForwardBarPayload(
        raw_bar_id=persisted.raw_bar_id,
        instrument=normalized_bar.instrument,
        ts=normalized_bar.ts,
        open=normalized_bar.open,
        high=normalized_bar.high,
        low=normalized_bar.low,
        close=normalized_bar.close,
        vwap=normalized_bar.vwap,
        major_news=normalized_bar.major_news,
    )
    await forward_bar_to_engine(settings.engine_base_url, forward_payload)

    return {
        "status": "accepted",
        "raw_bar_id": persisted.raw_bar_id,
        "forwarded": True,
    }


@app.post("/bars/tradingview", status_code=200)
async def ingest_tradingview_bar(payload: TradingViewWebhookPayload):
    # Symbol validation (legacy behavior: reject mismatch)
    raw_symbol = payload.symbol
    if raw_symbol is not None:
        raw_symbol = str(raw_symbol).strip()
        if settings.allowed_symbol and raw_symbol != settings.allowed_symbol:
            raise HTTPException(
                status_code=400,
                detail=f"Unexpected symbol '{raw_symbol}' (expected '{settings.allowed_symbol}')",
            )
        instrument = derive_instrument(raw_symbol)
    else:
        # No symbol in payload — derive from ALLOWED_SYMBOL config
        instrument = derive_instrument(settings.allowed_symbol)

    # Timestamp fallback: ts -> time -> current UTC ISO
    ts_str = payload.ts or payload.time or datetime.now(timezone.utc).isoformat()

    # Build IncomingBarPayload (the standard internal contract)
    internal_payload = IncomingBarPayload(
        instrument=instrument,
        ts=ts_str,
        open=Decimal(str(payload.open)),
        high=Decimal(str(payload.high)),
        low=Decimal(str(payload.low)),
        close=Decimal(str(payload.close)),
        vwap=Decimal(str(payload.vwap)),
        major_news=parse_bool(payload.major_news),
    )

    # Reuse existing pipeline: normalize -> persist -> forward
    normalized_bar = normalize_bar_payload(internal_payload)
    persisted = await persist_market_bar(settings.database_url, normalized_bar)

    if persisted.duplicate:
        return JSONResponse(
            status_code=409,
            content={
                "status": "duplicate",
                "raw_bar_id": persisted.raw_bar_id,
                "detail": "duplicate bar rejected",
            },
        )

    forward_payload = ForwardBarPayload(
        raw_bar_id=persisted.raw_bar_id,
        instrument=normalized_bar.instrument,
        ts=normalized_bar.ts,
        open=normalized_bar.open,
        high=normalized_bar.high,
        low=normalized_bar.low,
        close=normalized_bar.close,
        vwap=normalized_bar.vwap,
        major_news=normalized_bar.major_news,
    )
    await forward_bar_to_engine(settings.engine_base_url, forward_payload)

    return {
        "status": "accepted",
        "raw_bar_id": persisted.raw_bar_id,
    }
