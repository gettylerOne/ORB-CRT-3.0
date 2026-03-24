from fastapi import FastAPI, Response
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

from app.config import settings

app = FastAPI(title=settings.service_name)


@app.get("/health")
async def health():
    """Liveness probe. No external dependencies."""
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    """Readiness probe. Verifies DB connectivity."""
    try:
        engine = create_async_engine(settings.database_url)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await engine.dispose()
        return {"status": "ok"}
    except Exception as exc:
        return Response(
            content='{"status": "error", "detail": "db unreachable"}',
            status_code=503,
            media_type="application/json",
        )
