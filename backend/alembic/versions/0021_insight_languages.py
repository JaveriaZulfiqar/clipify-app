"""video_insights.languages — how many of the read comments were in each language (en, ur, roman_ur, ...).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0021"
down_revision: Union[str, None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("video_insights", sa.Column("languages", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("video_insights", "languages")
