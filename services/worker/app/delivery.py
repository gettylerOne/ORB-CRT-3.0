from __future__ import annotations

from app.config import Settings
from services.shared.delivery.telegram import TelegramConfig
from services.shared.delivery.telegram import TelegramSendInput
from services.shared.delivery.telegram import classify_delivery_failure
from services.shared.delivery.telegram import send_telegram_message
from services.shared.db.models import AlertEvent


def format_retry_message(alert_event: AlertEvent) -> str:
    lines = [
        f"{alert_event.strategy_name} alert",
        f"instrument={alert_event.instrument}",
        f"timestamp={alert_event.surfaced_at.isoformat()}",
        f"direction={alert_event.direction}",
        f"entry={alert_event.entry}",
        f"stop={alert_event.stop}",
        f"target={alert_event.target}",
        f"alert_id={alert_event.alert_id}",
    ]
    if alert_event.provisional:
        lines.insert(1, "provisional=true")
    return "\n".join(lines)


async def retry_telegram_delivery(
    settings: Settings,
    alert_event: AlertEvent,
    attempt_number: int,
) -> tuple[str, dict]:
    message = format_retry_message(alert_event)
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
                instrument=alert_event.instrument,
                alert_id=alert_event.alert_id,
                attempt_number=attempt_number,
            ),
        )
        return result.delivery_status, result.provider_response
    except Exception as exc:
        return classify_delivery_failure(exc), {"error": str(exc), "sent_text": message}
