"""The Magic Editor's add-object and cut-out routes, with the models, image services and storage replaced by stand-ins."""
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.dependencies import get_current_user
from app.routers import studio
from app.services import magic_edit


class FakeUser:
    id = uuid.uuid4()


@pytest.fixture
def client(monkeypatch):
    # The object prompt's everyday-name lookup is a language-model call: never made from the tests.
    monkeypatch.setattr(studio.image_prompt, "plan_picture", _no_looks)
    monkeypatch.setattr(studio.thumbnail_relevance, "shows", lambda image, main: None)
    saved = {}

    def new_asset(user, img, opaque=False):
        key = f"{len(saved):016x}.png"
        saved[key] = img
        return key

    monkeypatch.setattr(studio, "_new_asset", new_asset)
    monkeypatch.setattr(studio, "_load", lambda user, aid: Image.new("RGBA", (300, 200), (10, 20, 30, 255)))
    app = FastAPI()
    app.include_router(studio.router, prefix="/studio")
    app.dependency_overrides[get_current_user] = lambda: FakeUser()
    c = TestClient(app)
    c.saved = saved
    return c


def fake_cut(img, crop=True):
    return {"layer": Image.new("RGBA", (40, 60), (255, 0, 0, 255)) if crop else img.convert("RGBA"), "box": (1, 2, 40, 60)}


def test_object_from_the_image_model_is_cut_out_and_returned_as_a_layer(client, monkeypatch):
    def gen(prompt, w, h, dest):
        assert "plain white background" in prompt and prompt.startswith("product photo of one red electric guitar, a musical instrument.")
        assert "The guitar is the main subject" in prompt
        Image.new("RGB", (w, h), "white").save(dest)
        return dest

    async def looks(text):
        return {"looks": "red electric guitar, a musical instrument", "main": "guitar"}

    monkeypatch.setattr(studio.image_prompt, "plan_picture", looks)
    monkeypatch.setattr(studio.image_gen, "fetch_image", gen)
    monkeypatch.setattr(magic_edit, "cutout_main_object", fake_cut)
    r = client.post("/studio/magic/object", json={"prompt": "a red guitar"})
    assert r.status_code == 200
    assert r.json()["source"] == "ai" and (r.json()["width"], r.json()["height"]) == (40, 60)


def test_when_the_quota_is_used_up_a_stock_photo_is_cut_out_and_labelled(client, monkeypatch):
    monkeypatch.setattr(studio.image_gen, "fetch_image", lambda *a: None)
    monkeypatch.setattr(studio.image_prompt, "plan_picture", _no_looks)
    monkeypatch.setattr(studio.photo_cutout, "search_photos", lambda q, o, n: [{"url": "u1", "alt": "A brass lamp on a desk"}])
    monkeypatch.setattr(studio.photo_cutout, "download_image", lambda url: Image.new("RGB", (100, 100)))
    monkeypatch.setattr(magic_edit, "cutout_main_object", fake_cut)
    assert client.post("/studio/magic/object", json={"prompt": "lamp"}).json()["source"] == "stock"


async def _no_looks(text):
    return {"looks": "", "main": ""}


def test_a_stock_photo_of_something_else_is_never_used(client, monkeypatch):
    # "simple jerrycan" once came back as an army tank: the stock photo's own description must name what was asked for.
    monkeypatch.setattr(studio.image_gen, "fetch_image", lambda *a: None)
    monkeypatch.setattr(studio.image_prompt, "plan_picture", _no_looks)
    monkeypatch.setattr(studio.photo_cutout, "search_photos", lambda q, o, n: [{"url": "tank", "alt": "Military tank in a field"}])
    monkeypatch.setattr(studio.photo_cutout, "download_image", lambda url: Image.new("RGB", (100, 100)))
    for path in ("/studio/magic/object", "/studio/image"):
        r = client.post(path, json={"prompt": "simple jerrycan"})
        assert r.status_code == 502 and "no real photo" in r.json()["detail"]


def test_no_clean_cut_is_reported_not_faked(client, monkeypatch):
    def gen(prompt, w, h, dest):
        Image.new("RGB", (w, h)).save(dest)
        return dest

    def refuse(img, crop=True):
        raise ValueError("Could not find one clear object in the middle of this picture.")

    monkeypatch.setattr(studio.image_gen, "fetch_image", gen)
    monkeypatch.setattr(magic_edit, "cutout_main_object", refuse)
    r = client.post("/studio/magic/object", json={"prompt": "a busy street"})
    assert r.status_code == 422 and "clear object" in r.json()["detail"]
    assert not client.saved


def test_empty_prompt_and_missing_models(client, monkeypatch):
    assert client.post("/studio/magic/object", json={"prompt": "  "}).status_code == 400

    def missing(img, crop=True):
        raise magic_edit.MagicEditUnavailable("The editing model x is not installed on this server.")

    monkeypatch.setattr(magic_edit, "cutout_main_object", missing)
    r = client.post("/studio/magic/cutout-object", json={"asset_id": "0123456789abcdef.png"})
    assert r.status_code == 503 and "unavailable" in r.json()["detail"]


def test_cutout_object_keeps_the_layer_full_size(client, monkeypatch):
    seen = {}

    def cut(img, crop=True):
        seen["crop"] = crop
        return fake_cut(img, crop)

    monkeypatch.setattr(magic_edit, "cutout_main_object", cut)
    r = client.post("/studio/magic/cutout-object", json={"asset_id": "0123456789abcdef.png"})
    assert r.status_code == 200 and seen["crop"] is False
    assert client.saved[r.json()["asset_id"]].size == (300, 200)


def test_a_picture_the_checker_rejects_twice_is_returned_with_a_warning(client, monkeypatch):
    def gen(prompt, w, h, dest):
        Image.new("RGB", (w, h), "gray").save(dest)
        return dest

    async def plan(text):
        return {"looks": "Browning M1919, an American belt-fed machine gun", "main": "machine gun"}

    monkeypatch.setattr(studio.image_prompt, "plan_picture", plan)
    monkeypatch.setattr(studio.image_gen, "fetch_image", gen)
    monkeypatch.setattr(studio.thumbnail_relevance, "shows", lambda image, main: {"fits": False, "score": 2.0, "best": "a tank"})
    body = client.post("/studio/image", json={"prompt": "m1919 browning machine gun during world war 1"}).json()
    assert body["source"] == "ai" and body["checked"] is True and body["fits"] is False and body["main"] == "machine gun"
