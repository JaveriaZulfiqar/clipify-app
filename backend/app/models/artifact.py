import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Integer, Enum as SAEnum, JSON
from sqlalchemy.dialects.postgresql import UUID
import enum
from app.database import Base


class ArtifactType(str, enum.Enum):
    script = "script"
    voice = "voice"
    video = "video"
    thumbnail = "thumbnail"


class Artifact(Base):
    """Append-only, versioned output of a pipeline stage. One row per regeneration —
    never overwritten — so this table backs both version history (Module 1) and
    iterative-refinement variation tracking (Module 8)."""

    __tablename__ = "artifacts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("pipeline_jobs.id"), nullable=False, index=True)
    stage = Column(String, nullable=False)
    type = Column(SAEnum(ArtifactType), nullable=False)
    version_number = Column(Integer, nullable=False, default=1)
    storage_url = Column(String, nullable=False)
    metadata_json = Column(JSON, nullable=True)
    # Null = platform-agnostic (every artifact from a single-platform project,
    # and legacy rows from before this column existed). Set to "youtube" /
    # "facebook" only for a project whose Project.platform is "both", so the
    # two platforms' script/voice/thumbnail/video can coexist as separate
    # version histories under the same PipelineJob.
    platform = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
