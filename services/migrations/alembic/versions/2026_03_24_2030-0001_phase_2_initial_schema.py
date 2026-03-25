"""phase 2 initial schema

Revision ID: 0001
Revises:
Create Date: 2026-03-24 20:30:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


TIMESTAMPTZ = postgresql.TIMESTAMP(timezone=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "market_bars",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("instrument", sa.String(length=32), nullable=False),
        sa.Column("ts", TIMESTAMPTZ, nullable=False),
        sa.Column("open", sa.Numeric(18, 8), nullable=False),
        sa.Column("high", sa.Numeric(18, 8), nullable=False),
        sa.Column("low", sa.Numeric(18, 8), nullable=False),
        sa.Column("close", sa.Numeric(18, 8), nullable=False),
        sa.Column("vwap", sa.Numeric(18, 8), nullable=False),
        sa.Column("major_news", sa.Boolean(), nullable=False),
        sa.Column("ingest_metadata", JSONB, nullable=True),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
    )
    op.create_index(
        "ix_market_bars_instrument_ts",
        "market_bars",
        ["instrument", "ts"],
        unique=False,
    )

    op.create_table(
        "session_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("market_bar_id", sa.Integer(), nullable=True),
        sa.Column("session_day", sa.Date(), nullable=False),
        sa.Column("local_ts", TIMESTAMPTZ, nullable=False),
        sa.Column("in_or_window", sa.Boolean(), nullable=False),
        sa.Column("eligible_trade_window", sa.Boolean(), nullable=False),
        sa.Column("bar_closed", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(["market_bar_id"], ["market_bars.id"], ondelete="SET NULL"),
    )

    op.create_table(
        "strategy_decisions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("strategy_name", sa.String(length=64), nullable=False),
        sa.Column("phase", sa.String(length=128), nullable=False),
        sa.Column("fired", sa.Boolean(), nullable=False),
        sa.Column("decision_json", JSONB, nullable=False),
        sa.Column("session_snapshot_id", sa.Integer(), nullable=True),
        sa.Column("market_bar_id", sa.Integer(), nullable=True),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["session_snapshot_id"], ["session_snapshots.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["market_bar_id"], ["market_bars.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_strategy_decisions_strategy_created_at",
        "strategy_decisions",
        ["strategy_name", "created_at"],
        unique=False,
    )

    op.create_table(
        "routing_outcomes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("market_bar_id", sa.Integer(), nullable=True),
        sa.Column("session_snapshot_id", sa.Integer(), nullable=True),
        sa.Column("orb_phase", sa.String(length=128), nullable=True),
        sa.Column("orb_eligible", sa.Boolean(), nullable=False),
        sa.Column("crt_eligible", sa.Boolean(), nullable=False),
        sa.Column("crt_phase", sa.String(length=128), nullable=True),
        sa.Column("route_phase", sa.String(length=128), nullable=False),
        sa.Column("surfaced_count", sa.Integer(), nullable=False),
        sa.Column("surfaced_strategies", JSONB, nullable=True),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(["market_bar_id"], ["market_bars.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["session_snapshot_id"], ["session_snapshots.id"], ondelete="SET NULL"
        ),
    )

    op.create_table(
        "alert_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("alert_id", sa.String(length=128), nullable=False),
        sa.Column("setup_id", sa.String(length=128), nullable=False),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("strategy", sa.String(length=64), nullable=False),
        sa.Column("strategy_name", sa.String(length=64), nullable=False),
        sa.Column("session_day", sa.Date(), nullable=False),
        sa.Column("instrument", sa.String(length=32), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("entry", sa.Numeric(18, 8), nullable=False),
        sa.Column("stop", sa.Numeric(18, 8), nullable=False),
        sa.Column("target", sa.Numeric(18, 8), nullable=False),
        sa.Column("provisional", sa.Boolean(), nullable=False),
        sa.Column("qualification_basis", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=255), nullable=False),
        sa.Column("surfaced_at", TIMESTAMPTZ, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.UniqueConstraint(
            "setup_id",
            "alert_type",
            "strategy",
            name="uq_alert_events_setup_alert_type_strategy",
        ),
    )
    op.create_index("ix_alert_events_alert_id", "alert_events", ["alert_id"], unique=False)

    op.create_table(
        "alert_delivery_attempts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("alert_event_id", sa.Integer(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("provider_response", JSONB, nullable=True),
        sa.Column("attempted_at", TIMESTAMPTZ, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(["alert_event_id"], ["alert_events.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_alert_delivery_attempts_alert_event_id",
        "alert_delivery_attempts",
        ["alert_event_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_alert_delivery_attempts_alert_event_id", table_name="alert_delivery_attempts")
    op.drop_table("alert_delivery_attempts")
    op.drop_index("ix_alert_events_alert_id", table_name="alert_events")
    op.drop_table("alert_events")
    op.drop_table("routing_outcomes")
    op.drop_index("ix_strategy_decisions_strategy_created_at", table_name="strategy_decisions")
    op.drop_table("strategy_decisions")
    op.drop_table("session_snapshots")
    op.drop_index("ix_market_bars_instrument_ts", table_name="market_bars")
    op.drop_table("market_bars")
