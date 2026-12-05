"""Every built-in video template must only use values the pipeline really accepts, or "Make my video" would fail half way."""
import importlib.util
from pathlib import Path

from app.routers import voice
from app.routers.script import get_styles as list_styles
from app.services import sfx, visual_effects

spec = importlib.util.spec_from_file_location("m0022", Path(__file__).resolve().parent.parent / "alembic" / "versions" / "0022_video_templates.py")
m0022 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0022)
TEMPLATES = m0022.VIDEO_TEMPLATES


def test_there_are_templates_for_both_platforms_with_unique_names():
    assert len(TEMPLATES) >= 8
    assert len({t["name"] for t in TEMPLATES}) == len(TEMPLATES)
    assert {t["platform"] for t in TEMPLATES} == {"youtube", "facebook"}


def test_every_value_is_one_the_pipeline_accepts():
    styles = set(list_styles()["styles"])
    for t in TEMPLATES:
        name = t["name"]
        assert t["style"] in styles, name
        assert t["tone"] in voice.VOICE_MAP, name
        assert t["voice_gender"] in ("male", "female"), name
        assert t["voice_speed"] in voice.SPEED_MAP, name
        assert t["voice_pitch"] in voice.PITCH_MAP, name
        assert t["music_style"] in voice.MUSIC_KEYS, name
        assert t["caption_style"] in visual_effects.CAPTION_STYLES, name
        assert t["caption_position"] in visual_effects.CAPTION_POSITIONS, name
        assert t["caption_font"] in visual_effects.CAPTION_FONTS, name
        assert t["transition"] in ("none", "crossfade"), name
        assert t["sfx"] == "none" or t["sfx"] in sfx.SFX_KEYS, name
        assert t["duration"] in ("30", "45", "60", "90"), name
        assert t["accent"].startswith("#") and len(t["accent"]) == 7, name


def test_each_template_gives_the_script_writer_a_shape_and_an_example():
    for t in TEMPLATES:
        assert len(t["script_format"]) > 60 and len(t["example_topic"]) > 8 and len(t["description"]) > 30, t["name"]


def test_the_api_returns_the_video_fields():
    from app.models import Template
    from app.routers.templates import _to_response
    import uuid
    from datetime import datetime, timezone

    t = Template(id=uuid.uuid4(), user_id=None, created_at=datetime.now(timezone.utc), use_count=0, kind="video",
                 **{k: v for k, v in TEMPLATES[0].items()})
    r = _to_response(t)
    assert r.kind == "video" and r.is_builtin and r.caption_font == TEMPLATES[0]["caption_font"] and r.script_format
