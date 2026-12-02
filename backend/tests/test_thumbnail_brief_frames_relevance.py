import subprocess

import numpy as np
import pytest

from app.services import thumbnail_brief, thumbnail_frames, thumbnail_relevance


# ---- brief
def test_headline_is_cut_to_four_words_and_uppercased():
    assert thumbnail_brief.clean_headline("The secret nobody tells you about sleep") == "THE SECRET NOBODY TELLS"


def test_headline_falls_back_to_script_words_when_unusable():
    assert thumbnail_brief.clean_headline("", "Black holes bend time itself and more") == "BLACK HOLES BEND TIME"
    assert thumbnail_brief.clean_headline("!!! ???", "Cold plunges explained") == "COLD PLUNGES EXPLAINED"
    assert thumbnail_brief.clean_headline("", "") == "WATCH THIS"


def test_headline_never_exceeds_28_characters():
    assert len(thumbnail_brief.clean_headline("Extraordinarily unbelievable revolutionary", "")) <= 28


def test_parse_brief_reads_json_and_survives_garbage():
    b = thumbnail_brief.parse_brief('noise {"headline": "Why it fails", "subject": "a cracked phone screen", "mood": "tense"} noise', "x")
    assert b == {"headline": "WHY IT FAILS", "subject": "a cracked phone screen", "mood": "tense"}
    g = thumbnail_brief.parse_brief("not json at all", "Learn to code in ninety days with this plan")
    assert g["headline"] == "LEARN TO CODE IN" and g["subject"].startswith("Learn to code")


# ---- frames
def test_flat_frame_scores_below_a_detailed_one():
    rng = np.random.default_rng(1)
    flat = np.full((284, 160), 20, dtype=np.uint8)
    detailed = (rng.random((284, 160)) * 255).astype(np.uint8)
    assert thumbnail_frames.frame_score(flat) < thumbnail_frames.frame_score(detailed)


def test_a_face_of_useful_size_raises_the_score():
    rng = np.random.default_rng(2)
    img = (rng.random((284, 160)) * 200 + 20).astype(np.uint8)
    assert thumbnail_frames.frame_score(img, [(40, 60, 60, 60)]) > thumbnail_frames.frame_score(img, [])


def test_pick_times_spreads_choices_and_skips_lookalikes():
    rng = np.random.default_rng(3)
    a, b = rng.random((10, 10)).astype(np.float32) * 255, rng.random((10, 10)).astype(np.float32) * 255
    scored = [(0.10, 90.0, a), (0.14, 89.0, a + 1), (0.50, 70.0, b), (0.52, 69.0, b), (0.90, 10.0, a[::-1].copy())]
    picks = thumbnail_frames.pick_times(scored, 3)
    assert 0.10 in picks and 0.50 in picks
    assert 0.14 not in picks and 0.52 not in picks          # too close in time / same picture


def test_best_fractions_on_a_real_video(tmp_path):
    p = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=12:d=10", "-pix_fmt", "yuv420p", str(p)], check=True)
    fr = thumbnail_frames.best_fractions(str(p), 10.0, "ffmpeg", k=3)
    assert 1 <= len(fr) <= 3 and all(0.04 <= f <= 0.96 for f in fr) and fr == sorted(fr)


def test_best_fractions_returns_empty_for_a_missing_file():
    assert thumbnail_frames.best_fractions("/nonexistent.mp4", 10.0) == []


# ---- relevance
def test_percent_is_the_description_share_against_the_alternatives():
    assert thumbnail_relevance.to_percent([0.30, 0.10, 0.10, 0.10]) > 95        # clearly the best match
    assert thumbnail_relevance.to_percent([0.10, 0.30, 0.10, 0.10]) < 5         # an alternative fits better
    assert abs(thumbnail_relevance.to_percent([0.2, 0.2, 0.2, 0.2]) - 25.0) < 0.1


def test_combine_uses_both_scores_but_never_rescues_a_critical_fault():
    assert thumbnail_relevance.combine(80.0, 40.0) == 60.0
    assert thumbnail_relevance.combine(80.0, None) == 80.0
    assert thumbnail_relevance.combine(0.0, 100.0) == 0.0


def test_relevance_is_none_without_text_or_images():
    assert thumbnail_relevance.relevance([], "x") is None
    assert thumbnail_relevance.relevance([b"x"], "  ") is None


def _has_drawtext() -> bool:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " drawtext " in out


@pytest.mark.skipif(not _has_drawtext(), reason="this FFmpeg build has no drawtext filter (the server's does)")
def test_candidates_carry_text_free_pictures_for_the_topic_score(tmp_path, monkeypatch):
    import asyncio
    from app.services import thumbnail
    p = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=12:d=6", "-pix_fmt", "yuv420p", str(p)], check=True)

    async def no_ai(*a, **k):
        return None
    monkeypatch.setattr(thumbnail, "_generate_ai_background_thumbnail", no_ai)
    clean: dict = {}
    cands = asyncio.run(thumbnail.generate_thumbnail_candidates(p.read_bytes(), "TEST HEADLINE", "script", image_prompt="x", clean_out=clean))
    assert cands and all(label in clean for label, _ in cands)
    assert clean[cands[0][0]][:2] == b"\xff\xd8"          # a JPEG without the headline burned in
