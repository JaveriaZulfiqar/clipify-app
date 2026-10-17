import io

import numpy as np
import pytest

pytest.importorskip("googleapiclient")
pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from app.services import youtube_publish as yp  # noqa: E402


def noisy_png(w, h, seed=0):
    arr = np.random.default_rng(seed).integers(0, 255, (h, w, 3), dtype=np.uint8)
    b = io.BytesIO(); Image.fromarray(arr).save(b, "PNG"); return b.getvalue()


def test_large_png_becomes_a_jpeg_under_two_megabytes():
    png = noisy_png(1920, 1080)
    assert len(png) > 2 * 1024 * 1024                       # the kind of file the API rejects
    data, mime = yp.prepare_thumbnail(png)
    assert mime == "image/jpeg" and len(data) <= 2 * 1024 * 1024
    img = Image.open(io.BytesIO(data))
    assert img.format == "JPEG" and img.size == (1280, 720)    # 16:9 above 1280 wide is scaled to YouTube's recommended size


def test_other_shapes_keep_their_proportions_and_small_images_are_untouched_in_size():
    data, _ = yp.prepare_thumbnail(noisy_png(720, 1280))
    assert Image.open(io.BytesIO(data)).size == (720, 1280)
    data, _ = yp.prepare_thumbnail(noisy_png(640, 360))
    assert Image.open(io.BytesIO(data)).size == (640, 360)


def test_even_an_incompressible_picture_ends_under_the_limit():
    data, _ = yp.prepare_thumbnail(noisy_png(2560, 1440, seed=3))
    assert len(data) <= 2 * 1024 * 1024


def test_error_explanations():
    assert "phone-verified" in yp.explain_thumbnail_error(Exception("403 forbidden: doesn't have permissions to upload and set custom video thumbnails"))
    assert "rejected" in yp.explain_thumbnail_error(Exception("uploadSizeLimitExceeded"))
    assert "Reconnect" in yp.explain_thumbnail_error(Exception("invalid_grant"))


def test_set_thumbnail_retries_server_errors_but_not_403(monkeypatch):
    from googleapiclient.errors import HttpError

    class Resp:  # minimal httplib2-style response
        def __init__(self, status): self.status, self.reason = status, "x"

    calls = {"n": 0}

    class Req:
        def __init__(self, fail): self.fail = fail
        def execute(self):
            calls["n"] += 1
            if self.fail and calls["n"] < 3:
                raise HttpError(Resp(503), b"backend error")
            return {}

    class Thumbs:
        def __init__(self, fail): self.fail = fail
        def set(self, **kw): return Req(self.fail)

    class YT:
        def __init__(self, fail): self.fail = fail
        def thumbnails(self): return Thumbs(self.fail)

    monkeypatch.setattr(yp.time if hasattr(yp, "time") else __import__("time"), "sleep", lambda s: None)
    monkeypatch.setattr(yp, "build", lambda *a, **k: YT(True))
    yp.set_thumbnail("tok", "vid", noisy_png(640, 360))
    assert calls["n"] == 3                                  # two 503s retried, third succeeded

    class Forbidden(Req):
        def execute(self):
            calls["n"] += 1
            raise HttpError(Resp(403), b"forbidden")
    calls["n"] = 0
    monkeypatch.setattr(yp, "build", lambda *a, **k: type("Y", (), {"thumbnails": lambda self: type("T", (), {"set": lambda s, **kw: Forbidden(False)})()})())
    with pytest.raises(HttpError):
        yp.set_thumbnail("tok", "vid", noisy_png(640, 360))
    assert calls["n"] == 1                                  # a 403 is not retried


def test_channel_status_mapping(monkeypatch):
    def fake(status):
        class L:
            def execute(self): return {"items": [{"status": {"longUploadsStatus": status}}]} if status else {"items": []}

        class Ch:
            def list(self, **kw): return L()

        class Y:
            def channels(self): return Ch()
        return Y()
    for status, want in (("allowed", True), ("eligible", False), ("disallowed", False), ("longUploadsUnspecified", None)):
        monkeypatch.setattr(yp, "build", lambda *a, _s=status, **k: fake(_s))
        assert yp.channel_thumbnail_status("tok")["can_set_thumbnails"] is want
    monkeypatch.setattr(yp, "build", lambda *a, **k: fake(None))
    assert yp.channel_thumbnail_status("tok")["can_set_thumbnails"] is None
    monkeypatch.setattr(yp, "build", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert yp.channel_thumbnail_status("tok")["can_set_thumbnails"] is None
