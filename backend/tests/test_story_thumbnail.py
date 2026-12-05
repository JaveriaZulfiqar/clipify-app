"""The "Realistic scene" thumbnail and the fixes that came with it: a "Teacher vs AI" thumbnail once showed a screaming child, a
blurred stock background and the words "IMAGINE A SEASONED TEACHER OPENING A" (the script's first words)."""
import asyncio

from PIL import Image

from app.services import image_gen, photo_cutout, thumbnail_layers as tl, thumbnail_styles as ts
from app.services.thumbnail_brief import headline_from_title, parse_brief

PLAN = {
    "headline": "TEACHER VS AI", "sub": "WHO GRADES BETTER", "scene": "a classroom desk with essays", "person": "a teacher",
    "emotion": "shocked", "photo_query": "curious teacher", "bg_query": "classroom desk essays", "category": "educational",
    "subject": "", "request": "", "shot": "a shocked teacher watches a robot grade a stack of essays at her classroom desk",
}


def test_the_headline_falls_back_to_the_title_not_the_scripts_first_words():
    assert headline_from_title("Teacher vs. AI: Can AI Grade Your Essays?") == "TEACHER VS AI"
    assert headline_from_title("Top 3 Free Online Courses that changed my life") == "TOP 3 FREE ONLINE"
    script = "Imagine a seasoned teacher opening a stack of essays"
    assert parse_brief("", script, "Teacher vs. AI: Can AI Grade?")["headline"] == "TEACHER VS AI"
    assert parse_brief('{"headline": "AI GRADES ESSAYS"}', script, "Teacher vs. AI")["headline"] == "AI GRADES ESSAYS"


def test_the_shot_prompt_tells_one_story_and_leaves_room_for_words():
    p = ts.story_prompt(PLAN)
    assert p.startswith("Photorealistic YouTube thumbnail photo. a shocked teacher watches a robot grade")
    assert "left third of the frame is simple" in p and "no text" in p.lower()


def test_a_short_typed_request_is_drawn_as_asked():
    p = ts.story_prompt(dict(PLAN, request="simple jerrycan"))
    assert p.startswith("realistic photo of simple jerrycan.")


def test_the_words_go_on_the_side_away_from_the_person():
    x, w = ts.text_side((760, 40, 1240, 720))           # person on the right
    assert x < 100 and x + w <= 760
    x, w = ts.text_side((40, 40, 520, 720))             # person on the left
    assert x >= 560 and x + w <= ts.W
    assert ts.text_side(None) == (48, int(ts.W * 0.56))


def test_stock_people_must_be_who_the_topic_is_about(monkeypatch):
    assert ts.person_role(PLAN) == "teacher"
    assert ts.person_role(dict(PLAN, photo_query="excited young person")) == ""      # planner fell back: anyone expressive
    asked = []
    photos = [{"url": "kid", "alt": "Screaming child with hands on face"}, {"url": "t1", "alt": "Female teacher at a whiteboard"},
              {"url": "t2", "alt": "Teachers grading papers"}]
    monkeypatch.setattr(photo_cutout, "search_photos", lambda q, o, per_page=12: asked.append(q) or photos)
    downloaded = []
    monkeypatch.setattr(ts, "_download_many", lambda items: downloaded.extend(i["url"] for i in items) or [None for _ in items])
    ts._real_people(PLAN, 2)
    assert "kid" not in downloaded and set(downloaded) == {"t1", "t2"}
    assert "confident adult portrait smiling" not in asked


def _picture():
    return Image.new("RGB", (1024, 576), (40, 90, 160))


def _person_right(img):
    cut = Image.new("RGBA", img.size, (0, 0, 0, 0))
    cut.paste(Image.new("RGBA", (400, 600), (200, 150, 120, 255)), (800, 120))
    return cut, (800, 120, 1200, 720)


def test_the_realistic_picture_comes_apart_into_layers(monkeypatch):
    monkeypatch.setattr(ts, "person_in", _person_right)
    monkeypatch.setattr(tl, "_filled", lambda img, mask: img)
    d = tl.story_design(_picture(), PLAN)
    names = [l["name"] for l in d.layers]
    assert names == ["Background", "Person", "Headline", "Second line"]
    person = d.layers[1]
    assert (person["x"], person["y"], person["width"], person["height"]) == (800, 120, 400, 600)   # exactly where it was
    head = d.layers[2]
    assert head["text"].replace("\n", " ") == "TEACHER VS AI" and head["x"] + head["width"] <= 800
    assert d.layers[3]["fill"] == "#ffd84d"


def test_without_a_person_the_picture_stays_whole(monkeypatch):
    monkeypatch.setattr(ts, "person_in", lambda img: None)
    d = tl.story_design(_picture(), dict(PLAN, sub=""))
    assert [l["name"] for l in d.layers] == ["Picture", "Headline"]


def test_with_no_ai_picture_real_photos_are_used_and_said_so(monkeypatch):
    monkeypatch.setattr(ts, "story_pictures", lambda plan, n: [])
    monkeypatch.setattr(tl, "designs_for", lambda style, plan, n: (_ for _ in ()).throw(RuntimeError("no fitting person")))
    monkeypatch.setattr(photo_cutout, "search_photos", lambda q, o, per_page=12: [{"url": f"desk{i}", "alt": "Classroom desk with essays"} for i in range(3)])
    monkeypatch.setattr(ts, "_download_many", lambda items: [_picture() for _ in items])
    monkeypatch.setattr(ts, "person_in", lambda img: None)
    designs, source = tl.story_designs(PLAN, 2)
    assert source == "stock" and len(designs) == 2


def test_the_flat_version_keeps_the_person_bright_and_the_words_readable(monkeypatch):
    monkeypatch.setattr(ts, "person_in", _person_right)
    out = ts._compose_story(_picture(), PLAN)
    assert out.size == (ts.W, ts.H)
    assert out.getpixel((1000, 400)) == (200, 150, 120)          # the person is pasted back over the shade, untouched


def test_export_story_style_falls_back_to_the_topic_not_a_stranger(monkeypatch):
    monkeypatch.setattr(ts, "plan_shot", lambda *a, **k: _async(dict(PLAN)))
    monkeypatch.setattr(ts, "story_pictures", lambda plan, n: [])
    monkeypatch.setattr(ts, "_real_variants", lambda style, plan, n: [])
    monkeypatch.setattr(ts, "_scene_variants", lambda plan, n: [b"topic picture"] * n)
    assert asyncio.run(ts.generate_styled_thumbnails("story", "Teacher vs. AI")) == [b"topic picture"] * 2


async def _async(value):
    return value


def test_a_spent_flux_allowance_is_not_asked_again_for_a_while(monkeypatch):
    calls = []

    class Client:
        def __init__(self, *a, **k):
            calls.append(1)
            raise RuntimeError("You have exceeded your ZeroGPU runs limit")

    import gradio_client
    monkeypatch.setattr(gradio_client, "Client", Client)
    monkeypatch.setattr(image_gen, "_flux_spent_until", 0.0)
    monkeypatch.setattr(image_gen, "HF_TOKEN", "t")
    from pathlib import Path
    assert image_gen._flux_space("x", 512, 512, Path("/nonexistent")) is False
    first = len(calls)
    assert image_gen._flux_space("x", 512, 512, Path("/nonexistent")) is False
    assert len(calls) == first == 2
    assert not image_gen.available(good_only=True) or image_gen.CLOUDFLARE_API_TOKEN or image_gen.GEMINI_IMAGE_MODEL or image_gen.POLLINATIONS_API_KEY
