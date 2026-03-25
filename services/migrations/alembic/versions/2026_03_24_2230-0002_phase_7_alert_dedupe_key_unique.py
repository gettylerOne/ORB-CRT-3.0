"""phase 7 alert dedupe key unique

Revision ID: 0002
Revises: 0001
Create Date: 2026-03-24 22:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE alert_events SET dedupe_key = instrument || ':' || dedupe_key")
    op.create_unique_constraint(
        "uq_alert_events_dedupe_key",
        "alert_events",
        ["dedupe_key"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_alert_events_dedupe_key", "alert_events", type_="unique")
    op.execute(
        """
        UPDATE alert_events
        SET dedupe_key = split_part(dedupe_key, ':', 2)
        WHERE position(':' in dedupe_key) > 0
        """
    )
