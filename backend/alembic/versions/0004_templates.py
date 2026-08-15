"""templates — Module 11: parameter presets (not a media asset library, see
app/models/template.py's docstring for why) covering each of the 6 script
styles with sensible voice/visual defaults, seeded as shared built-ins
(user_id NULL).

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-14

"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

templates_table = sa.table(
    "templates",
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("user_id", postgresql.UUID(as_uuid=True)),
    sa.column("name", sa.String),
    sa.column("description", sa.String),
    sa.column("platform", sa.String),
    sa.column("style", sa.String),
    sa.column("tone", sa.String),
    sa.column("duration", sa.String),
    sa.column("voice_gender", sa.String),
    sa.column("voice_pitch", sa.String),
    sa.column("voice_speed", sa.String),
    sa.column("bg_music", sa.Boolean),
    sa.column("music_style", sa.String),
    sa.column("brightness", sa.Float),
    sa.column("contrast", sa.Float),
    sa.column("saturation", sa.Float),
    sa.column("zoom", sa.Boolean),
)

BUILTIN_TEMPLATES = [
    dict(
        name="Storytelling Reel",
        description="Warm narrative pacing with cinematic music — good for personal stories and case studies.",
        platform="youtube", style="storytelling", tone="casual", duration="60",
        voice_gender="female", voice_pitch="normal", voice_speed="1",
        bg_music=True, music_style="cinematic",
        brightness=0.0, contrast=1.05, saturation=1.05, zoom=True,
    ),
    dict(
        name="Quick Listicle",
        description="Fast cuts, energetic voice, upbeat music — built for '5 things you need to know' videos.",
        platform="youtube", style="listicle", tone="energetic", duration="30",
        voice_gender="male", voice_pitch="normal", voice_speed="1.25",
        bg_music=True, music_style="upbeat",
        brightness=0.05, contrast=1.1, saturation=1.1, zoom=True,
    ),
    dict(
        name="News Recap",
        description="Clean, formal delivery with no music — built for factual recap-style content.",
        platform="youtube", style="news", tone="formal", duration="45",
        voice_gender="male", voice_pitch="normal", voice_speed="1",
        bg_music=False, music_style=None,
        brightness=0.0, contrast=1.0, saturation=0.9, zoom=False,
    ),
    dict(
        name="Cash-Cow Hook",
        description="High-energy, high-pitch delivery tuned for maximum scroll-stopping opening seconds.",
        platform="facebook", style="cash-cow", tone="energetic", duration="30",
        voice_gender="female", voice_pitch="high", voice_speed="1.25",
        bg_music=True, music_style="upbeat",
        brightness=0.1, contrast=1.15, saturation=1.2, zoom=True,
    ),
    dict(
        name="Educational Explainer",
        description="Slower pacing and a calm formal tone for teaching a concept clearly.",
        platform="youtube", style="educational", tone="formal", duration="90",
        voice_gender="female", voice_pitch="normal", voice_speed="0.75",
        bg_music=True, music_style="ambient",
        brightness=0.0, contrast=1.0, saturation=1.0, zoom=False,
    ),
    dict(
        name="Motivational Push",
        description="Bold, driving delivery with cinematic music for motivational/inspirational content.",
        platform="youtube", style="motivational", tone="energetic", duration="60",
        voice_gender="male", voice_pitch="normal", voice_speed="1",
        bg_music=True, music_style="cinematic",
        brightness=0.05, contrast=1.1, saturation=1.1, zoom=True,
    ),
]


def upgrade() -> None:
    op.create_table(
        "templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("style", sa.String(), nullable=False),
        sa.Column("tone", sa.String(), nullable=False),
        sa.Column("duration", sa.String(), nullable=False),
        sa.Column("voice_gender", sa.String(), nullable=False),
        sa.Column("voice_pitch", sa.String(), nullable=False),
        sa.Column("voice_speed", sa.String(), nullable=False),
        sa.Column("bg_music", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("music_style", sa.String(), nullable=True),
        sa.Column("brightness", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("contrast", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("saturation", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("zoom", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_templates_user_id", "templates", ["user_id"])

    op.bulk_insert(
        templates_table,
        [{**t, "id": uuid.uuid4()} for t in BUILTIN_TEMPLATES],
    )


def downgrade() -> None:
    op.drop_table("templates")
