"""add thumbnail to artifacttype enum

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-14

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot run inside the same transaction as
    # other statements that might use the new value — autocommit block
    # keeps this migration safe under Alembic's default transactional DDL.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE artifacttype ADD VALUE IF NOT EXISTS 'thumbnail'")


def downgrade() -> None:
    # Postgres has no ALTER TYPE ... DROP VALUE — removing an enum value
    # requires rebuilding the type, not worth it for a downgrade path this
    # narrow. Leaving 'thumbnail' in place on downgrade is a no-op, not a
    # data-loss risk.
    pass
