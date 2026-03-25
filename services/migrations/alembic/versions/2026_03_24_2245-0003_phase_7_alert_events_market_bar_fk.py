"""phase 7 alert events market bar fk

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-24 22:45:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "alert_events",
        sa.Column("market_bar_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_alert_events_market_bar_id_market_bars",
        "alert_events",
        "market_bars",
        ["market_bar_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_alert_events_market_bar_id", "alert_events", ["market_bar_id"])


def downgrade() -> None:
    op.drop_index("ix_alert_events_market_bar_id", table_name="alert_events")
    op.drop_constraint(
        "fk_alert_events_market_bar_id_market_bars",
        "alert_events",
        type_="foreignkey",
    )
    op.drop_column("alert_events", "market_bar_id")
