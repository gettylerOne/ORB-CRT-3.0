"""phase 8 shadow comparisons

Revision ID: 0004
Revises: 0003
Create Date: 2026-03-24 23:30:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shadow_comparisons",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("raw_bar_id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("has_critical_divergence", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("comparison_json", JSONB(), nullable=False),
        sa.Column("session_day", sa.Date(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["raw_bar_id"],
            ["market_bars.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("raw_bar_id", "run_id", name="uq_shadow_comparisons_bar_run"),
    )
    op.create_index("ix_shadow_comparisons_session_day", "shadow_comparisons", ["session_day"])
    op.create_index("ix_shadow_comparisons_verdict", "shadow_comparisons", ["verdict"])


def downgrade() -> None:
    op.drop_index("ix_shadow_comparisons_verdict", table_name="shadow_comparisons")
    op.drop_index("ix_shadow_comparisons_session_day", table_name="shadow_comparisons")
    op.drop_table("shadow_comparisons")
