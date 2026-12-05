"""Template cards show a short real clip (streamed from Pexels, credited) instead of a colour gradient."""
import httpx

from app.services import stock_footage


def test_the_smallest_portrait_mp4_is_picked_and_credited(monkeypatch):
    reply = {"videos": [
        {"url": "https://pexels.com/v/1", "image": "https://img/1.jpg", "user": {"name": "Ana"},
         "video_files": [{"link": "https://v/land.mp4", "width": 1920, "height": 1080, "file_type": "video/mp4"}]},
        {"url": "https://pexels.com/v/2", "image": "https://img/2.jpg", "user": {"name": "Bilal"},
         "video_files": [
             {"link": "https://v/big.mp4", "width": 1080, "height": 1920, "file_type": "video/mp4"},
             {"link": "https://v/small.mp4", "width": 540, "height": 960, "file_type": "video/mp4"},
             {"link": "https://v/tiny.mp4", "width": 360, "height": 640, "file_type": "video/mp4"}]},
    ]}
    real = httpx.Client
    monkeypatch.setattr(stock_footage, "PEXELS_API_KEY", "k")
    monkeypatch.setattr(stock_footage.httpx, "Client",
                        lambda **kw: real(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=reply))))
    got = stock_footage.preview_clip("deep ocean")
    assert got == {"video": "https://v/small.mp4", "poster": "https://img/2.jpg", "credit": "Bilal", "page": "https://pexels.com/v/2"}


def test_no_key_means_no_preview(monkeypatch):
    monkeypatch.setattr(stock_footage, "PEXELS_API_KEY", None)
    assert stock_footage.preview_clip("ocean") is None
