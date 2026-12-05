import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class Preference(Base):
    __tablename__ = "preferences"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False, index=True)
    language = Column(String, nullable=True, default="English")
    default_style = Column(String, nullable=True, default="storytelling")
    default_voice = Column(String, nullable=True, default="casual-female")
    default_presenter = Column(String, nullable=True, default="")   # "" faceless, "avatar" or "photoreal"
    country = Column(String, nullable=True)                         # ISO code for trending ideas (services/regions.py); None until chosen
    default_persona = Column(String, nullable=True, default="")     # narrator persona used when a channel has none of its own
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
