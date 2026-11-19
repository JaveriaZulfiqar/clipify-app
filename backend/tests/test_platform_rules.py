"""Platform rules: length caps and where bottom captions sit."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import platform_rules as pr  # noqa: E402
from app.services.visual_effects import build_caption_ass  # noqa: E402

SRT = "1\n00:00:00,000 --> 00:00:01,000\nhello\n"


def test_a_length_within_the_limit_is_kept():
    assert pr.clamp_duration("youtube", 60) == (60, "")
    assert pr.clamp_duration("facebook", 90) == (90, "")


def test_a_length_over_the_limit_is_shortened_and_explained():
    seconds, note = pr.clamp_duration("facebook", 150)
    assert seconds == 90 and "Facebook Reels" in note and "90" in note
    seconds, note = pr.clamp_duration("youtube", 600)
    assert seconds == 180 and "YouTube Shorts" in note


def test_very_short_is_raised_to_the_minimum():
    assert pr.clamp_duration("youtube", 3)[0] == pr.MIN_SECONDS


def test_unknown_platform_behaves_like_youtube():
    assert pr.rules("tiktok") == pr.PLATFORMS["youtube"]
    assert pr.rules(None) == pr.PLATFORMS["youtube"]


def test_bottom_margin_never_shrinks_and_none_means_unchanged():
    assert pr.caption_bottom_margin(None, 130) == 130
    assert pr.caption_bottom_margin("youtube", 130) == 210
    assert pr.caption_bottom_margin("facebook", 130) == 260
    assert pr.caption_bottom_margin("youtube", 500) == 500


def _margin(ass: str) -> int:
    style = [l for l in ass.splitlines() if l.startswith("Style: Default")][0].split(",")
    return int(style[-2])   # MarginV is the second-to-last field


def test_captions_sit_higher_on_facebook_than_youtube_and_top_is_untouched():
    plain = _margin(build_caption_ass(SRT, "bold", "bottom"))
    yt = _margin(build_caption_ass(SRT, "bold", "bottom", platform="youtube"))
    fb = _margin(build_caption_ass(SRT, "bold", "bottom", platform="facebook"))
    assert plain < yt < fb
    assert _margin(build_caption_ass(SRT, "bold", "top", platform="facebook")) == _margin(build_caption_ass(SRT, "bold", "top"))
