from fastapi import FastAPI

from app.config import settings

app = FastAPI(title=settings.service_name)


@app.get("/health")
async def health():
    """Liveness probe. No external dependencies."""
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    """Readiness probe. Worker has no DB dependency in Phase 1."""
    return {"status": "ok"}
