"""personas — narrator persona per connected channel (accounts.persona) and a default (preferences.default_persona).

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-20

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0016"
down_revision: Union[str, None] = "0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("persona", sa.String(), nullable=True))
    op.add_column("preferences", sa.Column("default_persona", sa.String(), nullable=True, server_default=""))


def downgrade() -> None:
    op.drop_column("preferences", "default_persona")
    op.drop_column("accounts", "persona")
