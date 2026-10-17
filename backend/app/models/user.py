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
    # Custom profile picture, independent of Google's — either an uploaded
    # image (avatar_url) or a plain color swatch shown behind the user's
    # initial (avatar_color). At most one is meaningfully set at a time;
    # avatar_url wins when both are (see /auth/me's response shape).
    avatar_url = Column(String, nullable=True)
    avatar_color = Column(String, nullable=True)
    # TOTP two-factor auth — totp_secret is set (but totp_enabled stays
    # False) as soon as /me/2fa/setup is called, so a half-finished setup
    # doesn't silently start requiring a code; only /me/2fa/verify flips
    # totp_enabled once the user has proven they actually saved the secret.
    totp_secret = Column(EncryptedString, nullable=True)  # encrypted at rest (services/secret_box.py)
    totp_enabled = Column(Boolean, nullable=False, default=False)
    firebase_uid_legacy = Column(String, nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
