import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class BrandKit(Base):
    """A user's saved watermark/intro/outro assets — attach once to a
    project instead of re-uploading the same files every time. Deliberately
    separate from Template (scalar parameter presets only, no real assets)."""

    __tablename__ = "brand_kits"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    watermark_url = Column(String, nullable=True)
    watermark_position = Column(String, nullable=False, default="bottom-right")
    intro_url = Column(String, nullable=True)
    outro_url = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
