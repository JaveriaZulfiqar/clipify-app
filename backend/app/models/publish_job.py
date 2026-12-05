import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Enum as SAEnum, Boolean, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
import enum
from app.database import Base


class PublishStatus(str, enum.Enum):
    pending = "pending"
    uploading = "uploading"
    published = "published"
    failed = "failed"
    scheduled = "scheduled"
    canceled = "canceled"


class PublishJob(Base):
    """One row per publish attempt — a project can be published to multiple
    platforms, and a failed attempt can be retried, so this is its own
    append-style table rather than a field on Project/PipelineJob."""

    __tablename__ = "publish_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False, index=True)
    # Empty after the account was disconnected: the published video, its numbers and its analysis stay; reconnecting re-attaches them.
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=True, index=True)
    artifact_id = Column(UUID(as_uuid=True), ForeignKey("artifacts.id"), nullable=False)
    platform = Column(String, nullable=False)
    status = Column(SAEnum(PublishStatus), nullable=False, default=PublishStatus.pending)
    watermark = Column(Boolean, nullable=False, default=False)
    title = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    external_video_id = Column(String, nullable=True)
    external_url = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    published_at = Column(DateTime(timezone=True), nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    celery_task_id = Column(String, nullable=True)
    # Snapshot of the video's inputs at publish time (services/publish_features.py), kept beside the numbers it later earns.
    features = Column(JSON, nullable=True)
    # YouTube visibility chosen at publish time: "public", "unlisted" or "private" (empty means unlisted, the old fixed behaviour).
    privacy = Column(String, nullable=True)
