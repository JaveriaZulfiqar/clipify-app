"""accounts.needs_reauth — stored flag so a real auth failure (revoked/expired
token, either platform) is what drives "reconnect this account" in the UI,
not just YouTube's refresh_token presence. Set by publish_video (tasks.py) on
an auth-specific failure; cleared on a successful (re)connect or publish.

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-19

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("needs_reauth", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("accounts", "needs_reauth", server_default=None)


def downgrade() -> None:
    op.drop_column("accounts", "needs_reauth")
