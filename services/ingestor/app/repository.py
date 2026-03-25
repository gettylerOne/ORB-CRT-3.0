from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine

from app.schemas import NormalizedBar
from services.shared.db.models import MarketBar


@dataclass
class PersistResult:
    raw_bar_id: int
    duplicate: bool


async def persist_market_bar(database_url: str, normalized_bar: NormalizedBar) -> PersistResult:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            existing_id = await _find_duplicate(session, normalized_bar)
            if existing_id is not None:
                return PersistResult(raw_bar_id=existing_id, duplicate=True)

            market_bar = MarketBar(
                instrument=normalized_bar.instrument,
                ts=normalized_bar.ts,
                open=normalized_bar.open,
                high=normalized_bar.high,
                low=normalized_bar.low,
                close=normalized_bar.close,
                vwap=normalized_bar.vwap,
                major_news=normalized_bar.major_news,
                ingest_metadata=normalized_bar.ingest_metadata,
                created_at=normalized_bar.created_at,
            )
            session.add(market_bar)
            await session.commit()
            await session.refresh(market_bar)
            return PersistResult(raw_bar_id=market_bar.id, duplicate=False)
    finally:
        await engine.dispose()


async def _find_duplicate(session: AsyncSession, normalized_bar: NormalizedBar) -> int | None:
    stmt = (
        select(MarketBar.id)
        .where(MarketBar.instrument == normalized_bar.instrument)
        .where(MarketBar.ts == normalized_bar.ts)
        .where(MarketBar.open == normalized_bar.open)
        .where(MarketBar.high == normalized_bar.high)
        .where(MarketBar.low == normalized_bar.low)
        .where(MarketBar.close == normalized_bar.close)
        .where(MarketBar.vwap == normalized_bar.vwap)
        .where(MarketBar.major_news == normalized_bar.major_news)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()
