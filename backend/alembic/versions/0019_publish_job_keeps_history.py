"""publish_jobs.account_id may be empty, so disconnecting an account no longer erases what was published through it.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: Union[str, None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("publish_jobs", "account_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)


def downgrade() -> None:
    # Detached rows have no account to point at, so they cannot satisfy NOT NULL again.
    op.execute("DELETE FROM video_metrics WHERE publish_job_id IN (SELECT id FROM publish_jobs WHERE account_id IS NULL)")
    op.execute("DELETE FROM video_insights WHERE publish_job_id IN (SELECT id FROM publish_jobs WHERE account_id IS NULL)")
    op.execute("DELETE FROM publish_jobs WHERE account_id IS NULL")
    op.alter_column("publish_jobs", "account_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)
