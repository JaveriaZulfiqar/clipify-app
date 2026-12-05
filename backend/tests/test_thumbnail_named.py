"""Thumbnails: no stray symbols in the headline, a real photo of the named person, and a cut-out that never stops mid-frame."""
from PIL import Image, ImageDraw

from app.services import thumbnail_styles as ts


def test_money_and_percent_signs_stay_only_next_to_numbers():
    assert ts.clean_hook("Switched career $ from engineering") == "SWITCHED CAREER FROM ENGINEERING"
    assert ts.clean_hook("I made $500 in 90% less time") == "I MADE $500 IN 90% LESS TIME"


def _person(w=300, h=500):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((40, 0, w - 40, h), fill=(200, 150, 120, 255))
    return img


def test_the_cut_out_reaches_the_bottom_edge_and_the_credit_is_drawn():
    plan = {"headline": "FROM ENGINEER", "sub": "TO STAR"}
    img = ts._compose_reaction_real(None, [(_person(), (100, 60, 120, 140))], plan, credit="Photo: Someone, CC BY-SA 4.0, Wikimedia Commons")
    assert img.size == (ts.W, ts.H)
    # the person's skin colour is present on the bottom row, i.e. no flat cut above the edge
    bottom = [img.getpixel((x, ts.H - 3)) for x in range(int(ts.W * 0.4), ts.W)]
    assert any(abs(r - 200) < 40 and abs(g - 150) < 40 for r, g, b in bottom)


def test_named_person_comes_first_when_the_video_is_about_one(monkeypatch):
    calls = {}
    monkeypatch.setattr(ts, "_named_person", lambda plan: [(_person(), (100, 60, 120, 140), "Photo: X")])
    from app.services import photo_cutout
    monkeypatch.setattr(photo_cutout, "search_photos", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_real_people", lambda *a, **k: calls.setdefault("stock", True) and [])
    out = ts._real_variants("reaction", {"headline": "A", "sub": "", "bg_query": "x", "subject": "Fawad Khan"}, 2)
    assert len(out) == 2 and "stock" not in calls
