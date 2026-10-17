"""artifacts.platform — tags a script/voice/thumbnail/video artifact with
which platform it was generated for, so a "both" project can hold separate
YouTube and Facebook version histories under one PipelineJob. Null means
platform-agnostic (every artifact from a single-platform project, and every
row that existed before this column did).

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-19

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("artifacts", sa.Column("platform", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("artifacts", "platform")
