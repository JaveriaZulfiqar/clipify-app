"""scheduled publishing — publish_jobs.scheduled_at/celery_task_id, new PublishStatus values

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("COMMIT")
    op.execute("ALTER TYPE publishstatus ADD VALUE IF NOT EXISTS 'scheduled'")
    op.execute("ALTER TYPE publishstatus ADD VALUE IF NOT EXISTS 'canceled'")

    op.add_column("publish_jobs", sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("publish_jobs", sa.Column("celery_task_id", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("publish_jobs", "celery_task_id")
    op.drop_column("publish_jobs", "scheduled_at")
