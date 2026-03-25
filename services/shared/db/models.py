from sqlalchemy import Boolean
from sqlalchemy import Date
from sqlalchemy import ForeignKey
from sqlalchemy import Index
from sqlalchemy import Numeric
from sqlalchemy import String
from sqlalchemy import Text
from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from services.shared.db.base import Base


TIMESTAMPTZ = TIMESTAMP(timezone=True)


class MarketBar(Base):
    __tablename__ = "market_bars"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument: Mapped[str] = mapped_column(String(32), nullable=False)
    ts: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)
    open: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    high: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    low: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    close: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    vwap: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    major_news: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ingest_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)

    __table_args__ = (
        Index("ix_market_bars_instrument_ts", "instrument", "ts"),
    )


class SessionSnapshot(Base):
    __tablename__ = "session_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    market_bar_id: Mapped[int | None] = mapped_column(
        ForeignKey("market_bars.id", ondelete="SET NULL"),
        nullable=True,
    )
    session_day: Mapped[object] = mapped_column(Date, nullable=False)
    local_ts: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)
    in_or_window: Mapped[bool] = mapped_column(Boolean, nullable=False)
    eligible_trade_window: Mapped[bool] = mapped_column(Boolean, nullable=False)
    bar_closed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)


class StrategyDecision(Base):
    __tablename__ = "strategy_decisions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False)
    phase: Mapped[str] = mapped_column(String(128), nullable=False)
    fired: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    decision_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    session_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("session_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )
    market_bar_id: Mapped[int | None] = mapped_column(
        ForeignKey("market_bars.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)

    __table_args__ = (
        Index("ix_strategy_decisions_strategy_created_at", "strategy_name", "created_at"),
    )


class RoutingOutcome(Base):
    __tablename__ = "routing_outcomes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    market_bar_id: Mapped[int | None] = mapped_column(
        ForeignKey("market_bars.id", ondelete="SET NULL"),
        nullable=True,
    )
    session_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("session_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )
    orb_phase: Mapped[str | None] = mapped_column(String(128), nullable=True)
    orb_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    crt_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    crt_phase: Mapped[str | None] = mapped_column(String(128), nullable=True)
    route_phase: Mapped[str] = mapped_column(String(128), nullable=False)
    surfaced_count: Mapped[int] = mapped_column(nullable=False, default=0)
    surfaced_strategies: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)


class AlertEvent(Base):
    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    market_bar_id: Mapped[int | None] = mapped_column(
        ForeignKey("market_bars.id", ondelete="SET NULL"),
        nullable=True,
    )
    alert_id: Mapped[str] = mapped_column(String(128), nullable=False)
    setup_id: Mapped[str] = mapped_column(String(128), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False)
    session_day: Mapped[object] = mapped_column(Date, nullable=False)
    instrument: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    entry: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    stop: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    target: Mapped[object] = mapped_column(Numeric(18, 8), nullable=False)
    provisional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    qualification_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(255), nullable=False)
    surfaced_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "setup_id",
            "alert_type",
            "strategy",
            name="uq_alert_events_setup_alert_type_strategy",
        ),
        UniqueConstraint("dedupe_key", name="uq_alert_events_dedupe_key"),
        Index("ix_alert_events_market_bar_id", "market_bar_id"),
        Index("ix_alert_events_alert_id", "alert_id"),
    )


class AlertDeliveryAttempt(Base):
    __tablename__ = "alert_delivery_attempts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    alert_event_id: Mapped[int] = mapped_column(
        ForeignKey("alert_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_response: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    attempted_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)

    __table_args__ = (
        Index("ix_alert_delivery_attempts_alert_event_id", "alert_event_id"),
    )


class ShadowComparison(Base):
    __tablename__ = "shadow_comparisons"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    raw_bar_id: Mapped[int] = mapped_column(
        ForeignKey("market_bars.id", ondelete="CASCADE"),
        nullable=False,
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    has_critical_divergence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comparison_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    session_day: Mapped[object] = mapped_column(Date, nullable=False)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)

    __table_args__ = (
        UniqueConstraint("raw_bar_id", "run_id", name="uq_shadow_comparisons_bar_run"),
        Index("ix_shadow_comparisons_session_day", "session_day"),
        Index("ix_shadow_comparisons_verdict", "verdict"),
    )
