"""Typed thumbnail prompts must come back as what was typed: "simple jerrycan" once came back as a tank, then as a cartoon."""
import asyncio

from app.services import image_prompt as ip
from app.services import thumbnail_styles as ts

TANK = {"url": "tank", "alt": "Military tank driving through a dusty field"}
TRUCK = {"url": "truck", "alt": "Old army truck with jerry cans strapped to the side next to soldiers"}
CAN = {"url": "can", "alt": "Red jerry can on the ground"}
NO_ALT = {"url": "none", "alt": ""}


def test_plain_object_becomes_a_real_photo_at_real_size():
    p = ip.photo_prompt("simple jerrycan")
    assert p.startswith("realistic photo of simple jerrycan.")
    assert "photorealistic" in p and "True real-world size" in p


def test_the_literal_rewrite_and_main_subject_shape_the_prompt():
    p = ip.photo_prompt("m1919 browning machine gun during world war 1",
                        looks="Browning M1919, an American belt-fed machine gun on a low tripod, during World War I", main="machine gun")
    assert p.startswith("realistic photo of Browning M1919, an American belt-fed machine gun")
    assert "The machine gun is the main subject: in focus, clearly visible and shown whole." in p


def test_object_layer_prompt_keeps_the_whole_object_small_on_white():
    p = ip.photo_prompt("a red coffee mug", isolated=True)
    assert p.startswith("product photo of one red coffee mug.")
    assert "entire object visible" in p and "small in the frame" in p and "white background" in p


def _reply(content):
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": content}}]}
    async def post(*a, **k):
        return R()
    return post


def test_the_plan_is_used_when_it_keeps_the_request(monkeypatch):
    monkeypatch.setattr(ip.llm_provider, "post_chat", _reply(
        '{"looks": "Browning M1919, an American belt-fed machine gun on a low tripod, during World War I", "main": "machine gun"}'))
    plan = asyncio.run(ip.plan_picture("m1919 browning machine gun during world war 1"))
    assert plan["main"] == "machine gun" and plan["looks"].startswith("Browning M1919")


def test_a_rewrite_that_drops_the_request_is_thrown_away(monkeypatch):
    monkeypatch.setattr(ip.llm_provider, "post_chat", _reply('{"looks": "a tank firing on a battlefield", "main": "tank"}'))
    plan = asyncio.run(ip.plan_picture("m1919 browning machine gun during world war 1"))
    assert plan["looks"] == ""


def test_a_language_model_failure_just_leaves_the_plan_out(monkeypatch):
    async def down(*a, **k):
        raise RuntimeError("provider down")
    monkeypatch.setattr(ip.llm_provider, "post_chat", down)
    assert asyncio.run(ip.plan_picture("simple jerrycan")) == {"looks": "", "main": ""}
    assert asyncio.run(ip.prompt_for("simple jerrycan")) == ip.photo_prompt("simple jerrycan")


def _fake_services(monkeypatch, verdicts):
    from app.services import image_gen, thumbnail_relevance
    prompts = []

    def fetch(prompt, w, h, dest):
        prompts.append(prompt)
        dest.write_bytes(f"picture {len(prompts)}".encode())
        return dest

    seen = iter(verdicts)
    monkeypatch.setattr(image_gen, "fetch_image", fetch)
    monkeypatch.setattr(thumbnail_relevance, "shows", lambda image, main: next(seen))
    return prompts


PLAN = {"looks": "Browning M1919, an American belt-fed machine gun on a low tripod", "main": "machine gun"}
TANK_VERDICT = {"fits": False, "score": 1.5, "best": "a tank or armoured military vehicle"}


def test_a_picture_that_shows_something_else_is_drawn_again(monkeypatch, tmp_path):
    prompts = _fake_services(monkeypatch, [TANK_VERDICT, {"fits": True, "score": 99.0, "best": "machine gun"}])
    got = ip.make_picture("m1919 browning machine gun", PLAN, 1024, 576, tmp_path / "p.jpg")
    assert got == {"path": tmp_path / "p.jpg", "checked": True, "fits": True}
    assert len(prompts) == 2 and prompts[1].startswith("realistic close-up photo of machine gun, nothing else in the frame")
    assert (tmp_path / "p.jpg").read_bytes() == b"picture 2"


def test_a_right_picture_is_kept_without_a_second_try(monkeypatch, tmp_path):
    prompts = _fake_services(monkeypatch, [{"fits": True, "score": 99.0, "best": "machine gun"}])
    assert ip.make_picture("m1919 browning machine gun", PLAN, 1024, 576, tmp_path / "p.jpg")["fits"] is True
    assert len(prompts) == 1


def test_two_misses_keep_the_better_one_and_say_it_may_not_fit(monkeypatch, tmp_path):
    _fake_services(monkeypatch, [{"fits": False, "score": 20.0, "best": "a person"}, {"fits": False, "score": 5.0, "best": "a car"}])
    got = ip.make_picture("m1919 browning machine gun", PLAN, 1024, 576, tmp_path / "p.jpg")
    assert got["fits"] is False and (tmp_path / "p.jpg").read_bytes() == b"picture 1"


def test_without_the_checker_the_picture_is_used_unchecked(monkeypatch, tmp_path):
    _fake_services(monkeypatch, [None])
    assert ip.make_picture("simple jerrycan", {"looks": "", "main": ""}, 512, 512, tmp_path / "p.jpg")["checked"] is False


def test_a_requested_drawn_look_is_respected():
    for typed in ("cartoon jerrycan", "3D render of a sports car", "anime girl reading", "watercolor painting of a lake"):
        assert ip.asks_for_style(typed), typed
        assert "realistic photo" not in ip.photo_prompt(typed)
    for typed in ("simple jerrycan", "a rendering plant at night", "red coffee mug", "how to save money on groceries"):
        assert not ip.asks_for_style(typed), typed


def test_key_terms_drop_words_about_the_look():
    assert ip.key_terms("simple jerrycan") == ["jerrycan"]
    assert ip.key_terms("a realistic photo of a red coffee mug") == ["red", "coffee", "mug"]
    assert ip.search_query("simple jerrycan") == "jerrycan"


def test_stock_photo_must_show_what_was_typed():
    got = ip.matching_stock([TANK, NO_ALT, TRUCK, CAN], "simple jerrycan")
    assert [g["url"] for g in got] == ["can", "truck"]          # the tank and the undescribed photo are never used
    assert ip.matching_stock([TANK, NO_ALT], "simple jerrycan") == []


def test_plural_and_split_words_still_match():
    assert ip.match_score("Two jerry cans by a car", "jerrycan") == 1.0
    assert ip.match_score("Coffee mugs on a shelf", "coffee mug") == 1.0
    assert ip.match_score("A cup of tea", "coffee mug") == 0.0


def test_rank_keeps_everything_but_puts_the_fit_first():
    ranked = ip.rank_stock([TANK, TRUCK, CAN], "jerrycan")
    assert [r["url"] for r in ranked] == ["can", "truck", "tank"]


def test_planner_cannot_swap_a_short_request_for_something_else():
    plan = {"scene": "an army tank crossing a desert at sunset", "bg_query": "military vehicle desert"}
    ts.keep_request(plan, "simple jerrycan")
    assert plan["scene"] == "simple jerrycan" and plan["bg_query"] == "jerrycan"


def test_planner_keeps_its_own_scene_when_it_still_shows_the_request():
    plan = {"scene": "a red metal jerrycan on a garage floor", "bg_query": "jerrycan garage"}
    ts.keep_request(plan, "simple jerrycan")
    assert plan["scene"] == "a red metal jerrycan on a garage floor"


def test_long_titles_are_left_to_the_planner():
    plan = {"scene": "a kitchen counter with a shopping list and price tags", "bg_query": "kitchen counter groceries"}
    ts.keep_request(plan, "5 mind blowing facts about grocery shopping")
    assert plan["scene"].startswith("a kitchen counter")


def test_without_the_language_model_the_request_is_the_scene(monkeypatch):
    monkeypatch.setattr(ts, "GROQ_API_KEY", None)
    plan = asyncio.run(ts.plan_shot("Simple jerrycan", "", request="simple jerrycan"))
    assert plan["scene"] == "simple jerrycan" and plan["bg_query"] == "jerrycan" and plan["request"] == "simple jerrycan"


def test_studio_stock_fallback_gives_nothing_rather_than_a_wrong_picture(monkeypatch):
    from app.routers import studio
    from app.services import photo_cutout

    asked = {}
    monkeypatch.setattr(photo_cutout, "search_photos", lambda q, o, n=12: asked.setdefault("q", q) and [TANK, NO_ALT])
    monkeypatch.setattr(photo_cutout, "download_image", lambda url: (_ for _ in ()).throw(AssertionError("must not download " + url)))
    assert studio._stock_for("simple jerrycan", "landscape", 1) == []
    assert asked["q"] == "jerrycan"
