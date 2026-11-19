"""Thumbnail ranking: turning the technical checks into a score, choosing the recommended one, and counting manual picks."""
import io
import pathlib
import sys

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import thumbnail_rank as tr  # noqa: E402


def png(arr) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr.astype("uint8")).save(buf, format="PNG")
    return buf.getvalue()


def detailed(seed=1):
    rng = np.random.default_rng(seed)
    img = np.zeros((720, 1280, 3))
    img[:, :640] = 40
    img[:, 640:] = 200
    img += rng.normal(0, 12, img.shape)
    return np.clip(img, 0, 255)


def test_a_critical_fault_scores_zero():
    assert tr.score_report({"problems": [{"level": "critical"}], "metrics": {}}) == 0.0


def test_warnings_lower_the_score():
    m = {"contrast_at_feed_size": 60, "sharpness": 300}
    clean = tr.score_report({"problems": [], "metrics": m})
    warned = tr.score_report({"problems": [{"level": "warn"}, {"level": "warn"}], "metrics": m})
    assert clean == 100.0 and warned == pytest.approx(clean - 24)


def test_score_stays_between_0_and_100():
    assert 0 <= tr.score_report({"problems": [{"level": "warn"}] * 20, "metrics": {}}) <= 100


def test_flat_grey_image_scores_zero_and_a_detailed_one_scores_high():
    flat = png(np.full((720, 1280, 3), 128))
    good = png(detailed())
    assert tr.score_image(flat) == 0.0
    assert tr.score_image(good) > 60


def test_unreadable_bytes_score_zero_not_an_error():
    assert tr.score_image(b"not an image") == 0.0


def test_recommended_is_the_best_and_ties_keep_the_earlier():
    assert tr.recommended_index([40.0, 90.0, 70.0]) == 1
    assert tr.recommended_index([80.0, 80.0]) == 0
    assert tr.recommended_index([]) is None
    assert tr.recommended_index([0.0, 0.0]) is None


def test_pick_stats_wait_for_enough_data_before_claiming_anything():
    assert tr.pick_stats([]) == {"manual_picks": 0, "chose_recommended": 0, "share": None, "enough_data": False}
    s = tr.pick_stats([True, False, True])
    assert s["share"] == pytest.approx(0.667, abs=0.001) and s["enough_data"] is False
    assert tr.pick_stats([True] * 6 + [False] * 4)["enough_data"] is True
