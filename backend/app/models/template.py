import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, Float, DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class Template(Base):
    """A saved bundle of Script/Voice/Video Assembly settings a user can
    apply in one click instead of configuring every field by hand. Built-in
    templates (user_id NULL) are seeded by the migration and shared across
    everyone; a user can also save their own current settings as a custom
    template (user_id set, only visible to them).

    Deliberately just parameter presets, not a curated media/asset library —
    Video Assembly already sources real visuals per-scene from Pexels
    (stock_footage.py) and background music from the 4 styles voice.py
    already ships, so there's no static asset catalog for a template to
    point at. What varies between "video types" here is style/tone/pacing
    and voice/visual defaults, which is exactly what these columns capture.
    """

    __tablename__ = "templates"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)

    platform = Column(String, nullable=False, default="youtube")
    style = Column(String, nullable=False, default="storytelling")
    tone = Column(String, nullable=False, default="casual")
    duration = Column(String, nullable=False, default="60")

    voice_gender = Column(String, nullable=False, default="female")
    voice_pitch = Column(String, nullable=False, default="normal")
    voice_speed = Column(String, nullable=False, default="1")
    bg_music = Column(Boolean, nullable=False, default=False)
    music_style = Column(String, nullable=True)

    brightness = Column(Float, nullable=False, default=0.0)
    contrast = Column(Float, nullable=False, default=1.0)
    saturation = Column(Float, nullable=False, default=1.0)
    zoom = Column(Boolean, nullable=False, default=True)

    kind = Column(String, nullable=False, default="preset", server_default="preset")
    category = Column(String, nullable=True)
    script_format = Column(Text, nullable=True)
    example_topic = Column(String, nullable=True)
    caption_style = Column(String, nullable=True)
    caption_position = Column(String, nullable=True)
    caption_font = Column(String, nullable=True)
    transition = Column(String, nullable=True)
    sfx = Column(String, nullable=True)
    accent = Column(String, nullable=True)
    preview_url = Column(String, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    use_count = Column(Integer, nullable=False, default=0, server_default="0")
    last_used_at = Column(DateTime(timezone=True), nullable=True)
