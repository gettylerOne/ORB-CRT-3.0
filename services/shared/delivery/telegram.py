from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


TRANSIENT_FAILURE = "retry_pending"
TERMINAL_FAILURE = "failed_terminal"
DELIVERED = "delivered"


@dataclass(frozen=True)
class TelegramConfig:
    mode: str
    bot_token: str
    chat_id: str
    stub_fail_attempts: int
    force_retry_instrument_substring: str


@dataclass(frozen=True)
class TelegramSendInput:
    text: str
    instrument: str
    alert_id: str
    attempt_number: int


@dataclass(frozen=True)
class TelegramSendResult:
    delivery_status: str
    provider_response: dict[str, Any]


class TelegramPermanentError(RuntimeError):
    pass


def classify_delivery_failure(exc: Exception) -> str:
    if isinstance(exc, TelegramPermanentError):
        return TERMINAL_FAILURE
    return TRANSIENT_FAILURE


async def send_telegram_message(
    config: TelegramConfig,
    request: TelegramSendInput,
) -> TelegramSendResult:
    if (
        config.force_retry_instrument_substring
        and config.force_retry_instrument_substring in request.instrument
        and request.attempt_number == 1
    ):
        raise RuntimeError("forced transient failure for live-proof retry verification")

    if config.mode == "stub":
        if "PERMFAIL" in request.instrument:
            raise TelegramPermanentError("stub permanent failure")
        if "RETRY" in request.instrument and request.attempt_number <= config.stub_fail_attempts:
            raise RuntimeError("stub transient failure")
        return TelegramSendResult(
            delivery_status=DELIVERED,
            provider_response={
                "mode": "stub",
                "ok": True,
                "message_id": f"stub-{request.alert_id}-{request.attempt_number}",
                "sent_text": request.text,
            },
        )

    if not config.bot_token or not config.chat_id:
        raise TelegramPermanentError("telegram credentials missing")

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{config.bot_token}/sendMessage",
            data={"chat_id": config.chat_id, "text": request.text},
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise TelegramPermanentError(f"telegram api returned not-ok payload: {payload}")
        return TelegramSendResult(
            delivery_status=DELIVERED,
            provider_response={**payload, "sent_text": request.text},
        )
