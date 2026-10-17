"""users.avatar_url / avatar_color — a custom profile picture (uploaded, or a
plain color-swatch avatar) independent of the Google account picture, which
the app can't control and stops being reachable if the user changes it on
Google's side.

Revision ID: 0010
Revises: 0009
Create Date: 2026-09-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_url", sa.String(), nullable=True))
    op.add_column("users", sa.Column("avatar_color", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_color")
    op.drop_column("users", "avatar_url")
