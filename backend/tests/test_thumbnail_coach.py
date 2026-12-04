import io

import numpy as np
from PIL import Image

from app.services import thumbnail_coach as tc


def png(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr.astype("uint8")).save(buf, "PNG")
    return buf.getvalue()


def busy_picture(w=1280, h=720, seed=1) -> bytes:
    rng = np.random.default_rng(seed)
    base = rng.integers(40, 220, size=(h // 16, w // 16, 3))
    return png(np.kron(base, np.ones((16, 16, 1))))


def text(words, size=200):
    return {"type": "text", "visible": True, "text": words, "fontSize": size}


def ids(report, status=None):
    return {i["id"] for i in report["items"] if status in (None, i["status"])}


def test_text_report_counts_words_and_feed_size():
    r = tc.text_report({"width": 1280, "layers": [text("STUDY LIKE ORCHESTRA", 160), text("FOCUS", 90)]})
    assert r["words"] == 4
    assert r["smallest_px_in_feed"] == round(90 * 168 / 1280, 1)          # 11.8
    assert r["needed_font_size"] == 77                                      # 10 px at feed size


def test_text_report_ignores_hidden_and_empty_layers():
    d = {"width": 1280, "layers": [{**text("HIDDEN", 100), "visible": False}, text("   ", 100), {"type": "image"}]}
    assert tc.text_report(d)["words"] == 0


def test_small_text_and_too_many_words_are_flagged_as_fixes():
    d = {"width": 1280, "layers": [text("this is a very long sentence that nobody reads in a feed", 40)]}
    rep = tc.coach(busy_picture(), d)
    assert {"text-small", "too-many-words"} <= ids(rep, "fix")


def test_short_big_text_earns_good_marks():
    rep = tc.coach(busy_picture(), {"width": 1280, "height": 720, "layers": [text("STUDY LIKE ORCHESTRA", 200)]})
    assert {"few-words", "text-size"} <= ids(rep, "good")
    assert "text-small" not in ids(rep)


def test_no_text_is_a_warning_only_when_a_design_is_given():
    assert "no-text" in ids(tc.coach(busy_picture(), {"width": 1280, "layers": []}), "warn")
    assert "no-text" not in ids(tc.coach(busy_picture(), None))


def test_blank_and_dark_pictures_are_reported():
    flat = tc.coach(png(np.full((720, 1280, 3), 128)), None)
    assert "blank" in ids(flat, "fix") and flat["score"] == 0.0
    dark = tc.coach(png(np.kron(np.random.default_rng(2).integers(0, 46, (45, 80, 3)), np.ones((16, 16, 1)))), None)
    assert "dark" in ids(dark, "warn")


def test_topic_match_levels():
    assert "on-topic" in ids(tc.coach(busy_picture(), None, 80.0), "good")
    assert "topic-weak" in ids(tc.coach(busy_picture(), None, 45.0), "warn")
    assert "off-topic" in ids(tc.coach(busy_picture(), None, 10.0), "fix")


def test_items_are_sorted_fixes_first_and_score_is_bounded():
    d = {"width": 1280, "layers": [text("a b c d e f g h i j", 30)]}
    rep = tc.coach(busy_picture(), d, 20.0)
    order = [i["status"] for i in rep["items"]]
    assert order == sorted(order, key={"fix": 0, "warn": 1, "good": 2}.get)
    assert 0 <= rep["score"] <= 100 and rep["label"] in {"Strong", "Good", "Needs work"}
    assert "predict clicks" in rep["note"]


def test_better_design_scores_higher_than_worse_design():
    good = tc.coach(busy_picture(), {"width": 1280, "layers": [text("STUDY LIKE ORCHESTRA", 200)]}, 80.0)
    bad = tc.coach(busy_picture(), {"width": 1280, "layers": [text("a b c d e f g h i j", 30)]}, 10.0)
    assert good["score"] > bad["score"]
