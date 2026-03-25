import asyncio
from contextlib import suppress
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi import Response

from app.config import settings
from app.delivery import retry_telegram_delivery
from app.repository import get_alert_delivery_payload
from app.repository import get_retry_candidates
from app.repository import persist_retry_attempt
from app.repository import ready_check


app = FastAPI(title=settings.service_name)
_poll_task: asyncio.Task | None = None
CHICAGO = ZoneInfo("America/Chicago")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    try:
        await ready_check(settings.database_url)
        return {"status": "ok"}
    except Exception:
        return Response(
            content='{"status": "error", "detail": "db unreachable"}',
            status_code=503,
            media_type="application/json",
        )


async def process_retry_once() -> dict:
    now = datetime.now(CHICAGO)
    candidates = await get_retry_candidates(
        settings.database_url,
        now,
        settings.worker_retry_window_seconds,
        settings.worker_base_backoff_seconds,
        settings.worker_max_retries,
    )
    processed = []
    for candidate in candidates:
        alert_event = await get_alert_delivery_payload(settings.database_url, candidate.alert_event_id)
        if alert_event is None:
            continue
        delivery_status, provider_response = await retry_telegram_delivery(
            settings,
            alert_event,
            candidate.attempt_number,
        )
        await persist_retry_attempt(
            settings.database_url,
            candidate.alert_event_id,
            candidate.attempt_number,
            delivery_status,
            provider_response,
        )
        processed.append(
            {
                "alert_event_id": candidate.alert_event_id,
                "attempt_number": candidate.attempt_number,
                "delivery_status": delivery_status,
            }
        )
    return {"processed": processed, "count": len(processed)}


@app.on_event("startup")
async def startup_event():
    global _poll_task
    if not settings.worker_enable_poll_loop:
        return

    async def _poll_loop():
        while True:
            try:
                await process_retry_once()
            except Exception:
                pass
            await asyncio.sleep(settings.worker_poll_seconds)

    _poll_task = asyncio.create_task(_poll_loop())


@app.on_event("shutdown")
async def shutdown_event():
    global _poll_task
    if _poll_task is None:
        return
    _poll_task.cancel()
    with suppress(asyncio.CancelledError):
        await _poll_task
    _poll_task = None


@app.post("/run-once")
async def run_once():
    return await process_retry_once()
