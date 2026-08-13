"""publishing and analytics — accounts.token_expires_at, publish_jobs, video_metrics

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

publish_status_enum = postgresql.ENUM(
    "pending", "uploading", "published", "failed",
    name="publishstatus",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    publish_status_enum.create(bind, checkfirst=True)

    op.add_column("accounts", sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "publish_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("artifact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("artifacts.id"), nullable=False),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("status", publish_status_enum, nullable=False),
        sa.Column("watermark", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("external_video_id", sa.String(), nullable=True),
        sa.Column("external_url", sa.String(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_publish_jobs_project_id", "publish_jobs", ["project_id"])
    op.create_index("ix_publish_jobs_account_id", "publish_jobs", ["account_id"])

    op.create_table(
        "video_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("publish_job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("publish_jobs.id"), nullable=False),
        sa.Column("views", sa.Integer(), nullable=True),
        sa.Column("likes", sa.Integer(), nullable=True),
        sa.Column("comments", sa.Integer(), nullable=True),
        sa.Column("shares", sa.Integer(), nullable=True),
        sa.Column("watch_time_seconds", sa.Float(), nullable=True),
        sa.Column("hook_strength_score", sa.Float(), nullable=True),
        sa.Column("polled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_video_metrics_publish_job_id", "video_metrics", ["publish_job_id"])


def downgrade() -> None:
    op.drop_table("video_metrics")
    op.drop_table("publish_jobs")
    op.drop_column("accounts", "token_expires_at")
    publish_status_enum.drop(op.get_bind(), checkfirst=True)
