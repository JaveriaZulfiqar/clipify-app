import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Boolean
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
from app.services.secret_box import EncryptedString


class Account(Base):
    """A linked YouTube/Facebook page. Created with read-only scopes in Module 1;
    upgraded to publish scopes when the Export/Publishing module connects it."""

    __tablename__ = "accounts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    platform = Column(String, nullable=False)
    external_page_id = Column(String, nullable=False)
    display_name = Column(String, nullable=True)
    scopes = Column(String, nullable=True)
    # Encrypted at rest (services/secret_box.py); plain strings in Python.
    access_token = Column(EncryptedString, nullable=True)
    refresh_token = Column(EncryptedString, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    connected_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    # Set by publish_video (tasks.py) when a platform call fails with an
    # auth-specific error (revoked/expired token) — surfaced to the frontend
    # so "needs reconnect" reflects an actual failure instead of just
    # YouTube's refresh_token presence. Cleared on a successful (re)connect
    # or a successful publish.
    needs_reauth = Column(Boolean, nullable=False, default=False)
    # Who is speaking in this channel's videos (services/persona.py). Empty means "use the account default".
    persona = Column(String, nullable=True)
