"""templates.use_count — how many projects were started from each template (for the "most used" ranking).

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-20

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0015"
down_revision: Union[str, None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("templates", sa.Column("use_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("templates", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("templates", "last_used_at")
    op.drop_column("templates", "use_count")
