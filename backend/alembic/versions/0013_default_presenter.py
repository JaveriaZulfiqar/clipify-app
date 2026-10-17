"""preferences.default_presenter: the presenter style a person wants by default ('' faceless, 'avatar', 'photoreal') (requirements Module 1, FE-5).

Revision ID: 0013
Revises: 0012
Create Date: 2026-10-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("preferences", sa.Column("default_presenter", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("preferences", "default_presenter")
