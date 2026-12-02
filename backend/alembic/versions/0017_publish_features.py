"""publish_jobs.features — what was known about a video when it was published (length, hour, thumbnail scores, opening line).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0017"
down_revision: Union[str, None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("publish_jobs", sa.Column("features", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("publish_jobs", "features")
