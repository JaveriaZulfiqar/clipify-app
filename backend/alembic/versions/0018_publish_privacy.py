"""publish_jobs.privacy — who can see the YouTube video once it is posted (public, unlisted or private).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0018"
down_revision: Union[str, None] = "0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("publish_jobs", sa.Column("privacy", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("publish_jobs", "privacy")
