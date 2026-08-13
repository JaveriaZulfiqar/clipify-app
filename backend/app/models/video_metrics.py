import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Float
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class VideoMetrics(Base):
    """One row per polling snapshot of a published video's stats — append-only
    so the analytics dashboard can chart views/engagement over time, not just
    show a single current number."""

    __tablename__ = "video_metrics"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publish_job_id = Column(UUID(as_uuid=True), ForeignKey("publish_jobs.id"), nullable=False, index=True)
    views = Column(Integer, nullable=True)
    likes = Column(Integer, nullable=True)
    comments = Column(Integer, nullable=True)
    shares = Column(Integer, nullable=True)
    watch_time_seconds = Column(Float, nullable=True)
    hook_strength_score = Column(Float, nullable=True)
    polled_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
