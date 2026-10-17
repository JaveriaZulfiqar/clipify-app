import io

import numpy as np
import pytest

pytest.importorskip("PIL")
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from app.services import thumbnail_checks as tc  # noqa: E402


def good(w=1280, h=720):
    """A colourful, sharp picture with a calm bottom-right corner."""
    yy, xx = np.mgrid[0:h, 0:w]
    arr = np.stack([(xx / w * 255), (yy / h * 200 + 30), ((xx + yy) / (w + h) * 255)], axis=-1).astype(np.uint8)
    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img)
    for i in range(14):
        x, y = (i * 97) % (w - 260), (i * 61) % (h - 260)
        d.ellipse([x, y, x + 190, y + 190], fill=((i * 40) % 255, (i * 90) % 255, (i * 150) % 255), outline=(0, 0, 0), width=6)
    d.rectangle([int(w * 0.8), int(h * 0.86), w, h], fill=(40, 40, 60))      # calm corner
    return img


def png(img):
    b = io.BytesIO(); img.save(b, "PNG"); return b.getvalue()


def ids(res, level=None):
    return {p.id for p in res.problems if level is None or p.level == level}


def test_a_sound_thumbnail_passes():
    r = tc.check_thumbnail(png(good()))
    assert r.passed and not r.critical, r.problems
    assert r.metrics["aspect"] == "16:9" and r.metrics["width"] == 1280


def test_portrait_shorts_shape_is_accepted():
    r = tc.check_thumbnail(png(good(720, 1280)))
    assert not r.critical and r.metrics["aspect"] == "9:16"


@pytest.mark.parametrize("make,expected", [
    (lambda: png(Image.new("RGB", (1280, 720), (0, 0, 0))), "blank"),
    (lambda: png(good(320, 180)), "too-small"),
    (lambda: png(good(1000, 1000)), "aspect"),
    (lambda: b"definitely not an image", "unreadable"),
])
def test_critical_problems(make, expected):
    r = tc.check_thumbnail(make())
    assert not r.passed and expected in ids(r, "critical")


def test_wrong_format_is_critical():
    b = io.BytesIO(); good().save(b, "GIF")
    assert "format" in ids(tc.check_thumbnail(b.getvalue()), "critical")


def test_blur_darkness_and_busy_corner_are_warnings_not_failures():
    blurred = tc.check_thumbnail(png(good().filter(ImageFilter.GaussianBlur(14))))
    assert "soft" in ids(blurred, "warn") and blurred.passed
    night = Image.new("RGB", (1280, 720), (0, 0, 0))
    ImageDraw.Draw(night).rectangle([500, 250, 700, 450], fill=(255, 255, 255))     # a dark scene with one bright subject
    dark = tc.check_thumbnail(png(night))
    assert "dark" in ids(dark, "warn") and dark.passed
    busy = good()
    noise = (np.random.default_rng(0).random((100, 260)) * 255).astype(np.uint8)
    busy.paste(Image.fromarray(noise).convert("RGB"), (1020, 622))
    r = tc.check_thumbnail(png(busy))
    assert "badge-corner" in ids(r, "warn") and r.passed


def test_large_file_gets_mobile_size_warning():
    big = np.random.default_rng(1).integers(0, 255, (1440, 2560, 3), dtype=np.uint8)
    b = io.BytesIO(); Image.fromarray(big).save(b, "PNG")
    assert len(b.getvalue()) > tc.MOBILE_MAX_BYTES
    assert "mobile-size" in ids(tc.check_thumbnail(b.getvalue()), "warn")


def test_filter_candidates_drops_critical_but_never_all():
    items = [("0.15", png(good())), ("bad", png(Image.new("RGB", (1280, 720), (9, 9, 9)))), ("ai", b"junk")]
    kept, reports = tc.filter_candidates(items)
    assert [k for k, _ in kept] == ["0.15"] and set(reports) == {"0.15", "bad", "ai"}
    kept, _ = tc.filter_candidates([("a", b"junk"), ("b", b"junk")])
    assert len(kept) == 1                                  # everything failed: keep one rather than show nothing


def test_category_look_is_added_to_the_image_prompt_and_unknown_categories_are_ignored():
    pytest.importorskip("fastapi")
    from app.services import thumbnail_styles as ts
    base = {"person": "a young man", "scene": "a library", "emotion": "curious"}
    gaming, _, _ = ts._image_prompt("reaction", {**base, "category": "gaming"}, 0)
    story, _, _ = ts._image_prompt("reaction", {**base, "category": "storytelling"}, 0)
    none, _, _ = ts._image_prompt("reaction", {**base, "category": "made-up"}, 0)
    assert "neon" in gaming and "cinematic" in story and "neon" not in none and "cinematic" not in none
    assert all(k in ts.CATEGORY_LOOK for k in ("educational", "gaming", "entertainment", "commentary", "storytelling"))
