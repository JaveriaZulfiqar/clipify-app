import base64
import io

import numpy as np
import pytest
from PIL import Image

from app.services import magic_edit as me


class FakeLama:
    """Stands in for the LaMa session: paints the hole mid-grey, copies everything else."""
    def run(self, _outputs, feeds):
        img, mask = feeds["image"], feeds["mask"]
        assert img.shape == (1, 3, 512, 512) and mask.shape == (1, 1, 512, 512)
        out = img * (1 - mask) + 0.5 * mask
        return [out * 255.0]


def rect_mask(size, box):
    m = Image.new("L", size, 0)
    m.paste(255, box)
    return m


def test_window_is_square_when_the_picture_allows_it_and_stays_inside():
    w = me._window((600, 300, 640, 340), (1280, 720))
    assert w[2] - w[0] == w[3] - w[1]
    assert 0 <= w[0] and 0 <= w[1] and w[2] <= 1280 and w[3] <= 720
    assert w[0] <= 600 and w[2] >= 640 and w[1] <= 300 and w[3] >= 340


def test_window_for_a_huge_area_falls_back_to_a_rectangle():
    w = me._window((20, 20, 1200, 700), (1280, 720))
    assert w == (0, 0, 1280, 720)


def test_inpaint_changes_only_the_painted_area(monkeypatch):
    monkeypatch.setattr(me, "_session", lambda f: FakeLama())
    img = Image.new("RGB", (1280, 720), (200, 30, 30))
    out = me.inpaint(img, rect_mask(img.size, (600, 300, 660, 360)), grow=4)
    assert out.size == img.size
    assert out.getpixel((630, 330))[1] > 100            # the hole took the fill colour (grey, not the original red)
    assert out.getpixel((100, 100)) == (200, 30, 30)    # far away: untouched, still sharp
    assert out.getpixel((300, 650)) == (200, 30, 30)


def test_inpaint_with_an_empty_mask_returns_the_picture_unchanged(monkeypatch):
    monkeypatch.setattr(me, "_session", lambda f: (_ for _ in ()).throw(AssertionError("model must not run")))
    img = Image.new("RGB", (320, 240), (1, 2, 3))
    assert me.inpaint(img, Image.new("L", img.size, 0)).tobytes() == img.tobytes()


def test_inpaint_accepts_a_mask_of_another_size(monkeypatch):
    monkeypatch.setattr(me, "_session", lambda f: FakeLama())
    img = Image.new("RGB", (800, 400), (10, 200, 10))
    out = me.inpaint(img, rect_mask((400, 200), (150, 80, 250, 120)))     # half-size mask, as a browser canvas might send
    assert out.getpixel((400, 200))[0] > 100


class FakeSam:
    def __init__(self):
        self.encoder_input = None
        self.decoder_feeds = None


def fake_sessions(sam: FakeSam, h, w):
    class Enc:
        def run(self, _o, feeds):
            sam.encoder_input = feeds["input_image"]
            return [np.zeros((1, 256, 64, 64), dtype=np.float32)]

    class Dec:
        def run(self, _o, feeds):
            sam.decoder_feeds = feeds
            logits = np.full((1, 1, h, w), -5.0, dtype=np.float32)
            logits[0, 0, 100:200, 300:400] = 5.0
            return [logits, np.ones((1, 1), dtype=np.float32), np.zeros((1, 1, 256, 256), dtype=np.float32)]

    return lambda f: Enc() if f == me.SAM_ENCODER_FILE else Dec()


def test_select_scales_the_picture_and_the_clicks_into_the_1024_frame(monkeypatch):
    me._embeddings.clear()
    sam = FakeSam()
    monkeypatch.setattr(me, "_session", fake_sessions(sam, 720, 1280))
    mask = me.select(Image.new("RGB", (1280, 720)), [(640.0, 360.0, 1), (10.0, 10.0, 0)])
    assert mask.size == (1280, 720)
    assert mask.getpixel((350, 150)) == 255 and mask.getpixel((10, 10)) == 0
    assert sam.encoder_input.shape == (576, 1024, 3)                  # longest side resized to 1024, the model pads the rest itself
    feeds = sam.decoder_feeds
    assert feeds["point_coords"].shape == (1, 3, 2)                   # two clicks + the padding point SAM expects
    assert feeds["point_coords"][0, 0].tolist() == [512.0, 288.0]     # 640 * 0.8, 360 * 0.8
    assert feeds["point_labels"][0].tolist() == [1.0, 0.0, -1.0]
    assert feeds["orig_im_size"].tolist() == [720.0, 1280.0]


def test_select_needs_at_least_one_positive_click():
    with pytest.raises(ValueError):
        me.select(Image.new("RGB", (64, 64)), [])
    with pytest.raises(ValueError):
        me.select(Image.new("RGB", (64, 64)), [(1.0, 1.0, 0)])


def test_the_picture_is_only_read_once_for_several_clicks(monkeypatch):
    me._embeddings.clear()
    calls = {"enc": 0}
    sam = FakeSam()
    base = fake_sessions(sam, 100, 100)

    def counting(f):
        s = base(f)
        if f == me.SAM_ENCODER_FILE:
            calls["enc"] += 1
        return s

    monkeypatch.setattr(me, "_session", counting)
    img = Image.new("RGB", (100, 100))
    me.select(img, [(10.0, 10.0, 1)], "u:a")
    me.select(img, [(10.0, 10.0, 1), (20.0, 20.0, 1)], "u:a")
    assert calls["enc"] == 1


def test_lift_cuts_out_the_thing_and_reports_its_box(monkeypatch):
    monkeypatch.setattr(me, "_session", lambda f: FakeLama())
    img = Image.new("RGB", (640, 360), (0, 0, 255))
    img.paste((255, 0, 0), (100, 100, 200, 180))
    res = me.lift(img, rect_mask(img.size, (100, 100, 200, 180)), fill=True)
    assert res["box"] == (100, 100, 100, 80)
    layer = res["layer"]
    assert layer.mode == "RGBA" and layer.size == (100, 80)
    assert layer.getpixel((50, 40))[3] == 255 and layer.getpixel((50, 40))[:3] == (255, 0, 0)
    assert layer.getpixel((0, 0))[3] < 255                              # the edge is pulled in so no old background shows as a fringe
    assert res["background"].size == img.size
    assert me.lift(img, rect_mask(img.size, (100, 100, 200, 180)), fill=False)["background"] is None


def test_lift_with_nothing_selected_is_refused():
    with pytest.raises(ValueError):
        me.lift(Image.new("RGB", (64, 64)), Image.new("L", (64, 64), 0))


def test_erasing_on_a_cutout_makes_it_see_through_instead_of_inventing_background():
    layer = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
    layer.paste((0, 0, 0, 0), (0, 0, 100, 20))            # already has a transparent strip, so it counts as a cut-out
    assert me.has_transparency(layer) and not me.has_transparency(Image.new("RGB", (4, 4)))
    out = me.erase_transparent(layer, rect_mask(layer.size, (40, 40, 60, 60)))
    assert out.getpixel((50, 50))[3] < 20 and out.getpixel((10, 90))[3] == 255


def test_missing_model_files_give_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(me, "MODELS_DIR", tmp_path)
    me._sessions.clear()
    assert me.available() is False
    with pytest.raises(me.MagicEditUnavailable):
        me.inpaint(Image.new("RGB", (64, 64)), rect_mask((64, 64), (10, 10, 20, 20)))


def test_the_mask_sent_by_a_browser_canvas_is_read_from_its_alpha_channel():
    from app.routers.studio import _decode_mask, _mask_data_url

    canvas = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
    canvas.paste((255, 255, 255, 255), (10, 10, 20, 20))
    buf = io.BytesIO(); canvas.save(buf, "PNG")
    m = _decode_mask("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
    assert m.mode == "L" and m.getpixel((15, 15)) == 255 and m.getpixel((40, 40)) == 0
    # and a mask we send back round-trips: transparent where unselected, so the browser can tint it
    back = Image.open(io.BytesIO(base64.b64decode(_mask_data_url(m).split(",", 1)[1])))
    assert back.mode == "RGBA" and back.getpixel((15, 15))[3] == 255 and back.getpixel((40, 40))[3] == 0


def centre_blob_sessions(h, w, box):
    class Enc:
        def run(self, _o, feeds):
            return [np.zeros((1, 256, 64, 64), dtype=np.float32)]

    class Dec:
        def __init__(self):
            self.labels = None

        def run(self, _o, feeds):
            Dec.last = feeds
            logits = np.full((1, 1, h, w), -5.0, dtype=np.float32)
            x0, y0, x1, y1 = box
            logits[0, 0, y0:y1, x0:x1] = 5.0
            return [logits]

    return lambda f: Enc() if f == me.SAM_ENCODER_FILE else Dec(), Dec


def test_cutout_main_object_clicks_the_centre_and_rules_out_the_corners(monkeypatch):
    sess, dec = centre_blob_sessions(400, 400, (120, 100, 280, 300))
    monkeypatch.setattr(me, "_session", sess)
    img = Image.new("RGB", (400, 400), (255, 255, 255))
    res = me.cutout_main_object(img)
    assert dec.last["point_labels"][0].tolist() == [1.0, 0.0, 0.0, 0.0, 0.0, -1.0]
    assert dec.last["point_coords"][0, 0].tolist() == [512.0, 512.0]     # the centre, in the 1024 frame
    assert res["box"] == (120, 100, 160, 200) and res["layer"].size == (160, 200)
    full = me.cutout_main_object(img, crop=False)
    assert full["layer"].size == (400, 400) and full["layer"].getpixel((5, 5))[3] == 0 and full["layer"].getpixel((200, 200))[3] == 255


def test_cutout_main_object_refuses_when_nothing_clear_is_found(monkeypatch):
    for box in [(198, 198, 202, 202), (0, 0, 400, 400)]:           # a speck, or the whole picture
        sess, _ = centre_blob_sessions(400, 400, box)
        monkeypatch.setattr(me, "_session", sess)
        with pytest.raises(ValueError):
            me.cutout_main_object(Image.new("RGB", (400, 400)))


def test_a_cut_out_object_has_no_pin_holes_or_inner_holes():
    m = Image.new("L", (200, 200), 0)
    m.paste(255, (40, 40, 160, 160))
    for x in range(50, 150, 6):                  # a grid of one-pixel dots, as SAM leaves on a shiny surface
        for y in range(50, 150, 6):
            m.putpixel((x, y), 0)
    m.paste(0, (90, 90, 110, 110))               # a bigger hole fully inside the object
    solid = me._solid(m)
    assert solid.getpixel((50, 50)) == 255 and solid.getpixel((100, 100)) == 255
    assert solid.getpixel((10, 10)) == 0 and solid.getpixel((190, 100)) == 0      # outside stays outside
    assert solid.getbbox() == (40, 40, 160, 160)


def test_the_free_image_service_is_retried_once_after_a_short_wait():
    import httpx
    from app.services import image_gen as ig
    short = httpx.Response(402, text='{"error":{"code":"FREE_LIMIT","message":"Free limit reached: 1 image every 45 seconds per IP. Retry after 3s"}}')
    long = httpx.Response(402, text='{"error":{"message":"Retry after 44s"}}')
    assert ig._free_limit_wait(short) == 4.0
    assert ig._free_limit_wait(long) is None
    assert ig._free_limit_wait(httpx.Response(500, text="Retry after 1s")) is None
