from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine

from app.router_schemas import PersistedAlertEvent
from app.router_schemas import PersistedRoutingOutcome
from app.router_schemas import RouterDecision
from app.router_schemas import SurfacedAlert
from app.orb_schemas import PersistedStrategyDecision
from app.schemas import PersistedSessionSnapshot
from app.schemas import SessionClassification
from services.shared.db.models import AlertEvent
from services.shared.db.models import RoutingOutcome
from services.shared.db.models import SessionSnapshot
from services.shared.db.models import StrategyDecision


async def persist_session_snapshot(
    database_url: str,
    market_bar_id: int,
    classification: SessionClassification,
) -> PersistedSessionSnapshot:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            snapshot = SessionSnapshot(
                market_bar_id=market_bar_id,
                session_day=classification.session_day,
                local_ts=classification.local_ts,
                in_or_window=classification.in_or_window,
                eligible_trade_window=classification.eligible_trade_window,
                bar_closed=classification.bar_closed,
                created_at=classification.local_ts,
            )
            session.add(snapshot)
            await session.commit()
            await session.refresh(snapshot)
            return PersistedSessionSnapshot(session_snapshot_id=snapshot.id)
    finally:
        await engine.dispose()


async def persist_strategy_decision(
    database_url: str,
    market_bar_id: int,
    session_snapshot_id: int,
    decision,
) -> PersistedStrategyDecision:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            row = StrategyDecision(
                strategy_name=decision.strategy_name,
                phase=decision.phase,
                fired=decision.fired,
                decision_json=decision.decision_payload,
                session_snapshot_id=session_snapshot_id,
                market_bar_id=market_bar_id,
                created_at=decision.created_at,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return PersistedStrategyDecision(strategy_decision_id=row.id)
    finally:
        await engine.dispose()


async def persist_routing_outcome(
    database_url: str,
    market_bar_id: int,
    session_snapshot_id: int,
    decision: RouterDecision,
) -> PersistedRoutingOutcome:
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            row = RoutingOutcome(
                market_bar_id=market_bar_id,
                session_snapshot_id=session_snapshot_id,
                orb_phase=decision.orb_phase,
                orb_eligible=decision.orb_eligible,
                crt_eligible=decision.crt_eligible,
                crt_phase=decision.crt_phase,
                route_phase=decision.route_phase,
                surfaced_count=len(decision.surfaced_alerts),
                surfaced_strategies=[alert.strategy for alert in decision.surfaced_alerts],
                created_at=decision.created_at,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return PersistedRoutingOutcome(routing_outcome_id=row.id)
    finally:
        await engine.dispose()


async def persist_alert_events(
    database_url: str,
    alerts: list[SurfacedAlert],
    market_bar_id: int,
    session_day,
    instrument: str,
) -> list[PersistedAlertEvent]:
    if not alerts:
        return []

    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with session_factory() as session:
            rows: list[AlertEvent] = []
            for alert in alerts:
                instrument_scoped_setup_id = f"{instrument}:{alert.setup_id}"
                row = AlertEvent(
                    market_bar_id=market_bar_id,
                    alert_id=alert.alert_id,
                    setup_id=instrument_scoped_setup_id,
                    alert_type="surfaced",
                    strategy=alert.strategy,
                    strategy_name=alert.strategy_name,
                    session_day=session_day,
                    instrument=instrument,
                    direction=alert.direction,
                    entry=alert.entry,
                    stop=alert.stop,
                    target=alert.target,
                    provisional=alert.provisional,
                    qualification_basis=alert.qualification_basis,
                    dedupe_key=f"{instrument}:{alert.alert_id}",
                    surfaced_at=alert.surfaced_at,
                    created_at=alert.surfaced_at,
                )
                session.add(row)
                rows.append(row)

            await session.commit()
            for row in rows:
                await session.refresh(row)

            return [PersistedAlertEvent(alert_event_id=row.id) for row in rows]
    finally:
        await engine.dispose()
