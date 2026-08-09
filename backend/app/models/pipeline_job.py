import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
import enum
from app.database import Base


class PipelineStage(str, enum.Enum):
    input = "input"
    script = "script"
    voice = "voice"
    assembly = "assembly"
    editing = "editing"
    visual_improvement = "visual_improvement"
    done = "done"


class PipelineStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    paused = "paused"
    awaiting_feedback = "awaiting_feedback"
    failed = "failed"
    complete = "complete"


class PipelineJob(Base):
    __tablename__ = "pipeline_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False, index=True)
    current_stage = Column(SAEnum(PipelineStage), nullable=False, default=PipelineStage.input)
    status = Column(SAEnum(PipelineStatus), nullable=False, default=PipelineStatus.pending)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
