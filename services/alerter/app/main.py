from fastapi import FastAPI
from fastapi import Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings
from app.delivery import deliver_via_telegram
from app.repository import get_next_attempt_number
from app.repository import persist_delivery_attempt
from app.schemas import DeliveryBatchRequest


app = FastAPI(title=settings.service_name)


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


@app.post("/deliver")
async def deliver(batch: DeliveryBatchRequest):
    results = []
    for request in batch.alerts:
        attempt_number = await get_next_attempt_number(settings.database_url, request.alert_event_id)
        delivery_result = await deliver_via_telegram(settings, request, attempt_number)
        persisted = await persist_delivery_attempt(
            settings.database_url,
            request.alert_event_id,
            delivery_result.attempt_number,
            delivery_result.delivery_status,
            delivery_result.provider_response,
        )
        results.append(
            {
                "alert_event_id": persisted.alert_event_id,
                "delivery_attempt_id": persisted.delivery_attempt_id,
                "attempt_number": persisted.attempt_number,
                "delivery_status": persisted.delivery_status,
            }
        )
    return {"results": results}
