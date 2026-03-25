from __future__ import annotations

from typing import Sequence

import httpx

from app.delivery_schemas import DeliveryForwardResult
from app.delivery_schemas import DeliveryRequest


async def forward_surfaced_alerts(
    alerter_base_url: str,
    requests: Sequence[DeliveryRequest],
) -> list[DeliveryForwardResult]:
    if not requests:
        return []

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{alerter_base_url.rstrip('/')}/deliver",
            json={"alerts": [request.model_dump(mode="json") for request in requests]},
        )
        response.raise_for_status()
        payload = response.json()
        return [DeliveryForwardResult.model_validate(row) for row in payload["results"]]
