import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Boolean
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
from app.services.secret_box import EncryptedString


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    google_sub = Column(String, unique=True, nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=True)
    picture = Column(String, nullable=True)
    avatar_url = Column(String, nullable=True)
    avatar_color = Column(String, nullable=True)
    totp_secret = Column(EncryptedString, nullable=True)
    totp_enabled = Column(Boolean, nullable=False, default=False)
    firebase_uid_legacy = Column(String, nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
