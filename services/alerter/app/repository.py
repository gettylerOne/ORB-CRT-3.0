from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine

from app.schemas import PersistedDeliveryAttempt
from services.shared.db.models import AlertDeliveryAttempt
from services.shared.db.models import AlertEvent


CHICAGO = ZoneInfo("America/Chicago")


async def persist_delivery_attempt(
    database_url: str,
    alert_event_id: int,
    attempt_number: int,
    delivery_status: str,
    provider_response: dict | None,
) -> PersistedDeliveryAttempt:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            attempted_at = datetime.now(CHICAGO)
            row = AlertDeliveryAttempt(
                alert_event_id=alert_event_id,
                attempt_number=attempt_number,
                channel="telegram",
                delivery_status=delivery_status,
                provider_response=provider_response,
                attempted_at=attempted_at,
                created_at=attempted_at,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return PersistedDeliveryAttempt(
                alert_event_id=alert_event_id,
                delivery_attempt_id=row.id,
                attempt_number=attempt_number,
                delivery_status=delivery_status,
            )
    finally:
        await engine.dispose()


async def get_next_attempt_number(database_url: str, alert_event_id: int) -> int:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            result = await session.execute(
                select(AlertDeliveryAttempt.attempt_number)
                .where(AlertDeliveryAttempt.alert_event_id == alert_event_id)
                .order_by(AlertDeliveryAttempt.attempt_number.desc())
                .limit(1)
            )
            last_attempt = result.scalar_one_or_none()
            return 1 if last_attempt is None else last_attempt + 1
    finally:
        await engine.dispose()


async def get_alert_event(database_url: str, alert_event_id: int) -> AlertEvent | None:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            result = await session.execute(
                select(AlertEvent).where(AlertEvent.id == alert_event_id)
            )
            return result.scalar_one_or_none()
    finally:
        await engine.dispose()
