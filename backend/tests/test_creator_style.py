"""Style references (app/services/creator_style.py): link parsing, strength levels, copy guard. No network."""
import pathlib
import sys

import pytest

pytest.importorskip("boto3")
pytest.importorskip("httpx")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import creator_style as cs  # noqa: E402


@pytest.mark.parametrize("url,expected", [
    ("https://www.youtube.com/@Veritasium", ("handle", "@Veritasium")),
    ("youtube.com/@some.creator", ("handle", "@some.creator")),
    ("https://www.youtube.com/channel/UCHnyfMqiRRG1u-2MsSQLbXA", ("id", "UCHnyfMqiRRG1u-2MsSQLbXA")),
    ("https://www.youtube.com/user/vsauce1", ("user", "vsauce1")),
    ("https://www.youtube.com/c/SomeName", ("search", "SomeName")),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", ("video", "dQw4w9WgXcQ")),
    ("https://youtu.be/dQw4w9WgXcQ", ("video", "dQw4w9WgXcQ")),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", ("video", "dQw4w9WgXcQ")),
])
def test_channel_links_are_parsed(url, expected):
    assert cs._channel_ref(url) == expected


@pytest.mark.parametrize("bad", ["", "   ", "https://example.com/page", "not a link"])
def test_non_youtube_links_are_rejected(bad):
    with pytest.raises(cs.CreatorError):
        cs._channel_ref(bad)


PROFILE = {
    "summary": "Fast explainers.", "tone": "playful", "pacing": "short sentences", "vocabulary": "plain",
    "call_to_action": "ends with a question", "hook_patterns": ["surprising number then a question"],
    "structure": ["hook", "three facts", "twist"], "recurring_devices": ["direct address"], "typical_length_words": 90,
}
REF = [{"label": "Creator X", "profile": PROFILE, "notes": "keep it short"}]


def test_light_uses_only_hook_and_ending():
    text = cs.style_instructions(REF, "light")
    assert "surprising number" in text and "ends with a question" in text
    for omitted in ("playful", "short sentences", "three facts", "direct address", "90 words"):
        assert omitted not in text


def test_balanced_adds_structure_and_summary_but_not_tone():
    text = cs.style_instructions(REF, "balanced")
    assert "three facts" in text and "Fast explainers" in text
    assert "playful" not in text and "direct address" not in text


def test_strong_uses_everything_but_length_still_wins():
    text = cs.style_instructions(REF, "strong")
    for present in ("playful", "short sentences", "plain", "direct address", "requested length still wins"):
        assert present in text


def test_unknown_strength_falls_back_to_balanced_and_notes_are_kept():
    assert cs.style_instructions(REF, "bogus") == cs.style_instructions(REF, "balanced")
    assert "keep it short" in cs.style_instructions(REF, "light")


def test_overlap_guard_detects_copying_and_passes_new_wording():
    source = "nobody tells you the truth about how volcanoes really work every single day of the year"
    copied = "nobody tells you the truth about how volcanoes behave under pressure"
    fresh = "most people never hear what really happens deep inside a mountain of fire"
    assert cs.overlap_ratio(copied, [source]) > cs.MAX_OVERLAP
    assert cs.overlap_ratio(fresh, [source]) == 0.0
    assert cs.overlap_ratio("", [source]) == 0.0


def test_iso_duration_parsing():
    assert cs._iso_seconds("PT1H2M3S") == 3723 and cs._iso_seconds("PT45S") == 45 and cs._iso_seconds("") == 0
