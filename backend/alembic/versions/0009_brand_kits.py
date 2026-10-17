"""brand_kits — saved watermark/intro/outro assets a user attaches to a
project instead of re-uploading them every time. Separate table from
Template (which is deliberately scalar-parameter-only, no real assets) since
this stores actual media URLs.

Revision ID: 0009
Revises: 0008
Create Date: 2026-08-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "brand_kits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("watermark_url", sa.String(), nullable=True),
        sa.Column("watermark_position", sa.String(), nullable=False, server_default="bottom-right"),
        sa.Column("intro_url", sa.String(), nullable=True),
        sa.Column("outro_url", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.add_column(
        "projects",
        sa.Column("brand_kit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("brand_kits.id"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("projects", "brand_kit_id")
    op.drop_table("brand_kits")
