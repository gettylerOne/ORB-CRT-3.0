from __future__ import annotations

from datetime import datetime
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import desc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine

from app.schemas import RetryCandidate
from services.shared.db.models import AlertDeliveryAttempt
from services.shared.db.models import AlertEvent


CHICAGO = ZoneInfo("America/Chicago")


async def ready_check(database_url: str) -> None:
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            await conn.execute(select(1))
    finally:
        await engine.dispose()


async def get_retry_candidates(
    database_url: str,
    now: datetime,
    retry_window_seconds: int,
    base_backoff_seconds: int,
    max_retries: int,
) -> list[RetryCandidate]:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            latest_attempts = (
                select(
                    AlertDeliveryAttempt.alert_event_id,
                    AlertDeliveryAttempt.attempt_number,
                    AlertDeliveryAttempt.attempted_at,
                    AlertDeliveryAttempt.delivery_status,
                )
                .distinct(AlertDeliveryAttempt.alert_event_id)
                .order_by(AlertDeliveryAttempt.alert_event_id, desc(AlertDeliveryAttempt.attempt_number))
                .subquery()
            )

            result = await session.execute(
                select(
                    AlertEvent.id,
                    AlertEvent.alert_id,
                    AlertEvent.instrument,
                    latest_attempts.c.attempt_number,
                    latest_attempts.c.attempted_at,
                )
                .join(latest_attempts, latest_attempts.c.alert_event_id == AlertEvent.id)
                .where(latest_attempts.c.delivery_status == "retry_pending")
            )

            candidates: list[RetryCandidate] = []
            for alert_event_id, alert_id, instrument, attempt_number, attempted_at in result.all():
                if attempt_number >= max_retries:
                    continue
                if attempted_at + timedelta(seconds=retry_window_seconds) < now:
                    continue
                next_attempt_at = attempted_at + timedelta(
                    seconds=base_backoff_seconds * (2 ** max(attempt_number - 1, 0))
                )
                if next_attempt_at > now:
                    continue
                candidates.append(
                    RetryCandidate(
                        alert_event_id=alert_event_id,
                        alert_id=alert_id,
                        instrument=instrument,
                        attempt_number=attempt_number + 1,
                        next_attempt_at=next_attempt_at,
                    )
                )
            return candidates
    finally:
        await engine.dispose()


async def get_alert_delivery_payload(database_url: str, alert_event_id: int) -> AlertEvent | None:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            result = await session.execute(select(AlertEvent).where(AlertEvent.id == alert_event_id))
            return result.scalar_one_or_none()
    finally:
        await engine.dispose()


async def persist_retry_attempt(
    database_url: str,
    alert_event_id: int,
    attempt_number: int,
    delivery_status: str,
    provider_response: dict | None,
) -> int:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            now = datetime.now(CHICAGO)
            row = AlertDeliveryAttempt(
                alert_event_id=alert_event_id,
                attempt_number=attempt_number,
                channel="telegram",
                delivery_status=delivery_status,
                provider_response=provider_response,
                attempted_at=now,
                created_at=now,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row.id
    finally:
        await engine.dispose()
