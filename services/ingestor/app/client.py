import httpx

from app.schemas import ForwardBarPayload


async def forward_bar_to_engine(engine_base_url: str, payload: ForwardBarPayload) -> None:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{engine_base_url.rstrip('/')}/ingest",
            json=payload.model_dump(mode="json"),
        )
        response.raise_for_status()
