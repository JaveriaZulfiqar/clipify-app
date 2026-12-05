"""preferences.country — the country whose trends and search suggestions a person wants (ISO code, empty = not chosen yet).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0020"
down_revision: Union[str, None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("preferences", sa.Column("country", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("preferences", "country")
