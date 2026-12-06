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
    access_token = Column(EncryptedString, nullable=True)
    refresh_token = Column(EncryptedString, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    connected_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    needs_reauth = Column(Boolean, nullable=False, default=False)
    persona = Column(String, nullable=True)
