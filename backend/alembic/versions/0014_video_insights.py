"""video_insights — what the audience says about a published video (sentiment, themes, questions, suggestions).

Written by the scheduled analysis task and by the "Analyze now" button; append-only so earlier conclusions stay visible.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "video_insights",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("publish_job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("publish_jobs.id"), nullable=False, index=True),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column("comments_analyzed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("comments_total", sa.Integer(), nullable=True),
        sa.Column("views", sa.Integer(), nullable=True),
        sa.Column("likes", sa.Integer(), nullable=True),
        sa.Column("engagement_rate", sa.Float(), nullable=True),
        sa.Column("sentiment", sa.JSON(), nullable=True),
        sa.Column("themes", sa.JSON(), nullable=True),
        sa.Column("questions", sa.JSON(), nullable=True),
        sa.Column("suggestions", sa.JSON(), nullable=True),
        sa.Column("comparison", sa.JSON(), nullable=True),
    )
    op.alter_column("video_insights", "comments_analyzed", server_default=None)


def downgrade() -> None:
    op.drop_table("video_insights")
