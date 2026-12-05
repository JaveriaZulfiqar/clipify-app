"""Ready-made video templates: templates.kind, the script shape and the video look, and eight built-in video templates.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-05

"""
import uuid
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0022"
down_revision: Union[str, None] = "0021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_COLUMNS = [
    ("kind", sa.String(), {"nullable": False, "server_default": "preset"}),
    ("category", sa.String(), {"nullable": True}),
    ("script_format", sa.Text(), {"nullable": True}),
    ("example_topic", sa.String(), {"nullable": True}),
    ("caption_style", sa.String(), {"nullable": True}),
    ("caption_position", sa.String(), {"nullable": True}),
    ("caption_font", sa.String(), {"nullable": True}),
    ("transition", sa.String(), {"nullable": True}),
    ("sfx", sa.String(), {"nullable": True}),
    ("accent", sa.String(), {"nullable": True}),
    ("preview_url", sa.String(), {"nullable": True}),
]

# tests/test_video_templates.py checks every value below is one the pipeline really accepts.
VIDEO_TEMPLATES = [
    dict(name="5 Facts Countdown", category="Facts", platform="youtube", style="listicle", tone="energetic", duration="45",
         description="Five surprising facts counted down from 5 to 1, fast cuts and a pop on every cut.",
         script_format="Count down exactly five surprising facts about the topic, numbered from 5 down to 1. One or two short sentences per fact. Open with a one-line hook. End with a question that invites comments.",
         example_topic="Five facts about the deep ocean you never knew",
         voice_gender="male", voice_pitch="normal", voice_speed="1.25", bg_music=True, music_style="upbeat",
         brightness=0.04, contrast=1.12, saturation=1.15, zoom=True,
         caption_style="bold", caption_position="middle", caption_font="Bebas Neue", transition="none", sfx="pop", accent="#f59e0b"),
    dict(name="Story Time", category="Story", platform="youtube", style="storytelling", tone="casual", duration="60",
         description="A short personal-style story with a twist at the end, warm colours and soft dissolves.",
         script_format="Tell one short story in the first person: the situation, the problem, the turning point, and a twist or lesson in the last line. Simple spoken words.",
         example_topic="The day I missed my exam and learned to plan",
         voice_gender="female", voice_pitch="normal", voice_speed="1", bg_music=True, music_style="cinematic",
         brightness=0.02, contrast=1.05, saturation=1.08, zoom=True,
         caption_style="bold", caption_position="bottom", caption_font="Poppins", transition="crossfade", sfx="none", accent="#fb7185"),
    dict(name="Daily Motivation", category="Motivation", platform="youtube", style="motivational", tone="casual", duration="30",
         description="One strong idea, slow and calm, elegant captions in the middle of the screen.",
         script_format="One motivating idea only. Start with a bold one-line statement, explain it in three short sentences, finish with one sentence the viewer can repeat to themselves.",
         example_topic="Why small daily habits beat big plans",
         voice_gender="male", voice_pitch="low", voice_speed="1", bg_music=True, music_style="inspiring",
         brightness=-0.03, contrast=1.15, saturation=0.9, zoom=True,
         caption_style="classic", caption_position="middle", caption_font="DejaVu Serif", transition="crossfade", sfx="none", accent="#a78bfa"),
    dict(name="Breaking News", category="News", platform="youtube", style="news", tone="formal", duration="30",
         description="Headline first, the facts in order, what happens next. Captions at the top like a news ticker.",
         script_format="News-bulletin style: the headline in the first sentence, then who, what, where and when in plain words, then one line on what happens next. No opinions and no invented numbers.",
         example_topic="New rules for exams announced this week",
         voice_gender="male", voice_pitch="normal", voice_speed="1", bg_music=True, music_style="suspense",
         brightness=0.0, contrast=1.1, saturation=0.95, zoom=False,
         caption_style="bold", caption_position="top", caption_font="Bebas Neue", transition="none", sfx="whoosh", accent="#ef4444"),
    dict(name="How-To in 30 Seconds", category="Tutorial", platform="youtube", style="educational", tone="casual", duration="30",
         description="Three numbered steps and a quick tip. Clear captions and a click on every step.",
         script_format="Teach one practical thing in exactly three numbered steps (Step 1, Step 2, Step 3), each one sentence. Add one quick tip at the end.",
         example_topic="How to remember anything you study in three steps",
         voice_gender="female", voice_pitch="normal", voice_speed="1", bg_music=True, music_style="chill",
         brightness=0.05, contrast=1.05, saturation=1.05, zoom=True,
         caption_style="bold", caption_position="bottom", caption_font="Poppins", transition="none", sfx="click", accent="#22c55e"),
    dict(name="Mystery Files", category="Mystery", platform="youtube", style="storytelling", tone="formal", duration="60",
         description="A dark, tense mystery told step by step, with a hit on every cut and a cliffhanger.",
         script_format="Tell an unsolved or strange mystery in order: set the scene, the strange event, two clues, and end on an open question. Only well-known facts; say clearly what is unknown.",
         example_topic="The ship that was found sailing with no crew",
         voice_gender="male", voice_pitch="low", voice_speed="1", bg_music=True, music_style="suspense",
         brightness=-0.08, contrast=1.2, saturation=0.8, zoom=True,
         caption_style="bold", caption_position="middle", caption_font="DejaVu Sans", transition="crossfade", sfx="hit", accent="#64748b"),
    dict(name="Did You Know?", category="Facts", platform="facebook", style="educational", tone="energetic", duration="30",
         description="One amazing fact explained simply, bright colours, a ding when it lands. Made for Facebook Reels.",
         script_format="Start with 'Did you know' and one surprising fact, explain why it is true in two or three simple sentences, end by asking viewers to share it with a friend.",
         example_topic="Honey never goes bad",
         voice_gender="female", voice_pitch="high", voice_speed="1", bg_music=True, music_style="happy",
         brightness=0.06, contrast=1.05, saturation=1.2, zoom=True,
         caption_style="bold", caption_position="bottom", caption_font="Poppins", transition="none", sfx="ding", accent="#06b6d4"),
    dict(name="Product Spotlight", category="Business", platform="facebook", style="cash-cow", tone="energetic", duration="30",
         description="For a small business: the problem, the product, three benefits and a clear call to action.",
         script_format="Advert for a small business: name the customer's problem, introduce the product or service, give three short benefits, end with a clear call to action (visit, message or order). Do not invent prices, discounts or claims that were not given in the topic.",
         example_topic="Homemade organic honey from Swat, delivered in Islamabad",
         voice_gender="female", voice_pitch="normal", voice_speed="1", bg_music=True, music_style="upbeat",
         brightness=0.05, contrast=1.08, saturation=1.12, zoom=True,
         caption_style="bold", caption_position="middle", caption_font="Bebas Neue", transition="crossfade", sfx="swipe", accent="#3b82f6"),
]


def upgrade() -> None:
    for name, kind, kw in NEW_COLUMNS:
        op.add_column("templates", sa.Column(name, kind, **kw))
    table = sa.table(
        "templates",
        sa.column("id", sa.dialects.postgresql.UUID(as_uuid=True)), sa.column("user_id", sa.dialects.postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String), sa.column("description", sa.String), sa.column("platform", sa.String), sa.column("style", sa.String),
        sa.column("tone", sa.String), sa.column("duration", sa.String), sa.column("voice_gender", sa.String), sa.column("voice_pitch", sa.String),
        sa.column("voice_speed", sa.String), sa.column("bg_music", sa.Boolean), sa.column("music_style", sa.String),
        sa.column("brightness", sa.Float), sa.column("contrast", sa.Float), sa.column("saturation", sa.Float), sa.column("zoom", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)), sa.column("use_count", sa.Integer),
        *[sa.column(name, kind) for name, kind, _ in NEW_COLUMNS],
    )
    now = datetime.now(timezone.utc)
    op.bulk_insert(table, [{**t, "id": uuid.uuid4(), "user_id": None, "kind": "video", "created_at": now, "use_count": 0} for t in VIDEO_TEMPLATES])


def downgrade() -> None:
    op.execute("DELETE FROM templates WHERE kind = 'video' AND user_id IS NULL")
    for name, _, _ in reversed(NEW_COLUMNS):
        op.drop_column("templates", name)
