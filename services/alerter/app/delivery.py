from __future__ import annotations

from app.config import Settings
from app.schemas import DeliveryAttemptResult
from app.schemas import DeliveryRequest
from services.shared.delivery.telegram import TelegramConfig
from services.shared.delivery.telegram import TelegramSendInput
from services.shared.delivery.telegram import classify_delivery_failure
from services.shared.delivery.telegram import send_telegram_message


def format_telegram_message(request: DeliveryRequest) -> str:
    lines = [
        f"{request.strategy_name} alert",
        f"instrument={request.instrument}",
        f"timestamp={request.surfaced_at.isoformat()}",
        f"direction={request.direction}",
        f"entry={request.entry}",
        f"stop={request.stop}",
        f"target={request.target}",
        f"alert_id={request.alert_id}",
    ]
    if request.provisional:
        lines.insert(1, "provisional=true")
    return "\n".join(lines)


async def deliver_via_telegram(
    settings: Settings,
    request: DeliveryRequest,
    attempt_number: int,
) -> DeliveryAttemptResult:
    message = format_telegram_message(request)
    try:
        result = await send_telegram_message(
            TelegramConfig(
                mode=settings.telegram_mode,
                bot_token=settings.telegram_bot_token,
                chat_id=settings.telegram_chat_id,
                stub_fail_attempts=settings.telegram_stub_fail_attempts,
                force_retry_instrument_substring=settings.telegram_force_retry_instrument_substring,
            ),
            TelegramSendInput(
                text=message,
                instrument=request.instrument,
                alert_id=request.alert_id,
                attempt_number=attempt_number,
            ),
        )
        return DeliveryAttemptResult(
            attempt_number=attempt_number,
            delivery_status=result.delivery_status,
            provider_response=result.provider_response,
        )
    except Exception as exc:
        return DeliveryAttemptResult(
            attempt_number=attempt_number,
            delivery_status=classify_delivery_failure(exc),
            provider_response={"error": str(exc), "sent_text": message},
        )
