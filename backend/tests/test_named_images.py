"""Real photos for scenes about a named person or place: only freely licensed Wikimedia Commons files, never Wikipedia's own
fair-use files (posters, logos), and only when the page found is clearly the one named."""
import json

import httpx
from PIL import Image

from app.services import named_images as n


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_vague_phrase_does_not_match_some_random_page():
    def handler(request):
        return httpx.Response(200, json={"query": {"search": [{"title": "Sunrise Industries"}]}})
    assert n._page_title(_client(handler), "a calm morning") is None


def test_the_named_page_is_accepted():
    def handler(request):
        return httpx.Response(200, json={"query": {"search": [{"title": "Fawad Khan"}]}})
    assert n._page_title(_client(handler), "Fawad Khan") == "Fawad Khan"


def test_only_free_commons_photos_are_used_in_the_order_asked():
    pages = {
        "1": {"title": "File:A.jpg", "imagerepository": "shared", "imageinfo": [{"width": 800, "height": 1200, "thumburl": "https://x/a.jpg",
              "extmetadata": {"LicenseShortName": {"value": "CC BY 3.0"}, "Artist": {"value": "<a href='#'>Jane</a>"}}}]},
        "2": {"title": "File:Poster.jpg", "imagerepository": "local", "imageinfo": [{"width": 800, "height": 1200, "thumburl": "https://x/p.jpg",
              "extmetadata": {"LicenseShortName": {"value": "Fair use"}}}]},
        "3": {"title": "File:B.jpg", "imagerepository": "shared", "imageinfo": [{"width": 800, "height": 1200, "thumburl": "https://x/b.jpg",
              "extmetadata": {"LicenseShortName": {"value": "All rights reserved"}}}]},
        "4": {"title": "File:C.jpg", "imagerepository": "shared", "imageinfo": [{"width": 900, "height": 600, "thumburl": "https://x/c.jpg",
              "extmetadata": {"LicenseShortName": {"value": "Public domain"}}}]},
    }

    def handler(request):
        return httpx.Response(200, json={"query": {"pages": pages}})
    got = n._file_infos(_client(handler), ["File:C.jpg", "File:Poster.jpg", "File:A.jpg", "File:B.jpg"])
    assert [g["url"] for g in got] == ["https://x/c.jpg", "https://x/a.jpg"]
    assert got[1]["credit"] == "Photo: Jane, CC BY 3.0, Wikimedia Commons"


def test_logos_and_maps_are_skipped_and_other_peoples_photos_need_the_name():
    items = [
        {"type": "image", "title": "File:Lead_portrait.jpg", "leadImage": True},
        {"type": "image", "title": "File:Party_logo.png"},
        {"type": "image", "title": "File:Some_band_on_stage.jpg"},
        {"type": "image", "title": "File:Fawad_at_awards.jpg"},
        {"type": "image", "title": "File:Map_of_Lahore.svg"},
    ]

    def handler(request):
        return httpx.Response(200, content=json.dumps({"items": items}))
    assert n._file_names(_client(handler), "Fawad Khan", "Fawad Khan") == ["File:Lead_portrait.jpg", "File:Fawad_at_awards.jpg"]


def test_the_photo_is_laid_out_whole_on_a_9_16_frame(tmp_path):
    out = n.compose(Image.new("RGB", (900, 600), (200, 30, 30)), "Photo: Jane, CC BY 3.0, Wikimedia Commons", tmp_path / "p.jpg")
    img = Image.open(out)
    assert img.size == (1080, 1920)
    r, g, b = img.getpixel((540, 960))
    assert r > 150 and g < 80                                     # the photo itself sits in the middle, uncropped


def test_nothing_is_fetched_for_an_empty_subject(tmp_path):
    assert n.pictures_for("", tmp_path) == []


def test_stock_searches_lose_the_names_that_no_stock_library_has():
    from app.services.scene_plan import filmable
    assert filmable("Fawad Khan interview", "Fawad Khan", []) == "interview"
    assert filmable("Humsafar drama set", "Humsafar (TV series)", []) == "drama set"
    assert filmable("university lecture hall", "", ["Fawad Khan"]) == "university lecture hall"
