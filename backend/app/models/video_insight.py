import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class VideoInsight(Base):
    """One analysis of a published video's audience reaction (comments, likes, views). Append-only, like VideoMetrics,
    so the history of what the system concluded stays visible. `comments_analyzed` and `comments_total` let the scheduler
    skip a video until enough new comments have arrived to be worth another model call."""

    __tablename__ = "video_insights"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publish_job_id = Column(UUID(as_uuid=True), ForeignKey("publish_jobs.id"), nullable=False, index=True)
    analyzed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    comments_analyzed = Column(Integer, nullable=False, default=0)   # how many comments the model read
    comments_total = Column(Integer, nullable=True)                  # the video's comment count when it was analysed
    views = Column(Integer, nullable=True)
    likes = Column(Integer, nullable=True)
    engagement_rate = Column(Float, nullable=True)                   # (likes + comments) / views
    sentiment = Column(JSON, nullable=True)                          # {"positive": n, "neutral": n, "negative": n}
    languages = Column(JSON, nullable=True)                          # {"en": n, "roman_ur": n, "ur": n, ...} of the comments read
    themes = Column(JSON, nullable=True)                             # what commenters talk about
    questions = Column(JSON, nullable=True)                          # what viewers ask or request
    suggestions = Column(JSON, nullable=True)                        # advice for the next video
    comparison = Column(JSON, nullable=True)                         # this video against the creator's earlier ones
