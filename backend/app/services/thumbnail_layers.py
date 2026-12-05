"""Layered thumbnails for the Studio editor — the same real-photo layouts as
thumbnail_styles.py, but delivered as separate editable layers (background,
each person, badge shapes, headline text) instead of one flat picture, plus a
"magic layers" splitter that turns any flat image into a background layer and
a subject layer.

A design is plain JSON the browser editor understands:

    {"width": 1280, "height": 720,
     "layers": [{"id", "type": "image"|"text"|"shape", "name", "x", "y",
                 "width", "height", "rotation", "opacity", "visible", "locked", ...}]}

Image layers point at assets by id (see routers/studio.py); this module only
creates the pictures and the layout, it never touches storage.
"""
import io
import uuid

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.services import thumbnail_styles as ts

W, H = ts.W, ts.H
FONT = "Anton"


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _jpg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


class Design:
    def __init__(self, width: int = W, height: int = H):
        self.width, self.height = width, height
        self.layers: list[dict] = []
        self.assets: dict[str, bytes] = {}

    def _base(self, type_: str, name: str, x: float, y: float, w: float, h: float, **extra) -> dict:
        layer = {
            "id": uuid.uuid4().hex[:10], "type": type_, "name": name, "x": x, "y": y, "width": w, "height": h,
            "rotation": 0, "opacity": 1, "visible": True, "locked": False, **extra,
        }
        self.layers.append(layer)
        return layer

    def image(self, name: str, img: Image.Image, x: float, y: float, opaque: bool = False, **extra) -> dict:
        asset_id = uuid.uuid4().hex[:16] + (".jpg" if opaque else ".png")
        self.assets[asset_id] = _jpg(img) if opaque else _png(img.convert("RGBA"))
        return self._base("image", name, x, y, img.width, img.height, assetId=asset_id, **extra)

    def text(self, name: str, text: str, x: float, y: float, width: float, size: int, fill="#ffffff", stroke="#000000",
             stroke_width: float = 0, align="left", line_height: float = 1.0, shadow: bool = False, font: str = FONT) -> dict:
        lines = text.count("\n") + 1
        return self._base(
            "text", name, x, y, width, size * line_height * lines, text=text, fontFamily=font, fontSize=size, fill=fill,
            stroke=stroke, strokeWidth=stroke_width, align=align, lineHeight=line_height, shadow=shadow,
        )

    def shape(self, name: str, shape: str, x: float, y: float, w: float, h: float, fill="#ffffff", stroke="#ffffff",
              stroke_width: float = 0, radius: float = 0, glow: str | None = None, **extra) -> dict:
        return self._base("shape", name, x, y, w, h, shape=shape, fill=fill, stroke=stroke, strokeWidth=stroke_width,
                          cornerRadius=radius, glow=glow, **extra)

    def spec(self) -> dict:
        return {"width": self.width, "height": self.height, "layers": self.layers}


def _with_outline(cut: Image.Image, px: int = 12) -> Image.Image:
    """Trimmed cut-out with a white edge baked in (so it works as one layer)."""
    cut = ts._trim(cut)
    pad = px + 6
    canvas = Image.new("RGBA", (cut.width + 2 * pad, cut.height + 2 * pad), (0, 0, 0, 0))
    alpha = Image.new("L", canvas.size, 0)
    alpha.paste(cut.getchannel("A"), (pad, pad))
    edge = Image.new("RGBA", canvas.size, (255, 255, 255, 255))
    edge.putalpha(alpha.filter(ImageFilter.MaxFilter(px * 2 + 1)).filter(ImageFilter.GaussianBlur(1.2)))
    canvas.alpha_composite(edge)
    canvas.alpha_composite(cut, (pad, pad))
    return canvas


def _fit_text(text: str, box_w: int, box_h: int, max_size: int, max_lines: int, stroke: int = 0):
    draw = ImageDraw.Draw(Image.new("RGB", (W, H)))
    font, lines, lh = ts._wrap_fit(draw, text, box_w, box_h, max_size, max_lines=max_lines, stroke=stroke)
    return font.size, "\n".join(lines), lh / font.size, len(lines), lh


def _background(background: Image.Image | None, dark: bool, tint: tuple = (30, 70, 160)) -> Image.Image:
    if background is None:
        return ts._dark_backdrop(None, tint).convert("RGB")
    if dark:
        return ts._dark_backdrop(background, tint).convert("RGB")
    # Sharp, like the real thing: a blurred, darkened background is what made these look unlike real YouTube thumbnails.
    return ts._vignette(ts._boost(ts._cover(background, W, H)), 0.3)


def build(style: str, plan: dict, group: list, background: Image.Image | None) -> Design:
    d = Design()
    headline, sub = plan["headline"], plan.get("sub", "")
    text_all = headline + (f" {sub}" if sub else "")

    if style == "reaction":
        d.image("Background", _background(background, dark=False), 0, 0, opaque=True)
        person, face = group[0]
        bbox = person.getchannel("A").getbbox() or (0, 0, person.width, person.height)
        cut = person.crop(bbox)
        scale = min((W * 0.30) / max(face[2], 1), 2.4 * H / cut.height) if face else (H * 1.35) / cut.height
        big = cut.resize((max(int(cut.width * scale), 1), max(int(cut.height * scale), 1)), Image.LANCZOS)
        x = int(W * 0.62 - big.width / 2)
        y = int(H * 0.42 - (face[1] + face[3] / 2 - bbox[1]) * scale) if face else int(H * 0.04)
        y = min(y, H - int(big.height * 0.55))
        if face:                                   # the whole head stays in the frame ...
            y = max(y, int(14 - (face[1] - bbox[1] - face[3] * 0.55) * scale))
        # ... and the body reaches past the bottom edge: a body that stopped mid-frame showed its flat cut (and the photo's floor
        # under it) as a box below the person.
        y = max(y, H - big.height)
        framed = _with_outline(big, 14)
        d.image("Person", framed, x - 20, y - 20)
        size, txt, lh, n, _ = _fit_text(text_all, int(W * 0.46), int(H * 0.55), 190, 3, stroke=10)
        d.text("Headline", txt, 40, H - 40 - size * lh * n, int(W * 0.46), size, stroke_width=10, line_height=lh)

    elif style == "duo":
        d.image("Background", _background(background, dark=True, tint=(30, 80, 190)), 0, 0, opaque=True)
        a = ts._trim(group[0][0])
        b = ts._trim(group[1 % len(group)][0])
        if len(group) > 1:
            b = b.transpose(Image.FLIP_LEFT_RIGHT)
        for i, (cut, cx) in enumerate(((a, int(W * 0.2)), (b, int(W * 0.8)))):
            c = ts._scale_to_height(cut, int(H * 0.88))
            if c.width > W * 0.36:
                c = c.resize((int(W * 0.36), int(c.height * W * 0.36 / c.width)), Image.LANCZOS)
            framed = _with_outline(c, 12)
            d.image(f"Person {i + 1}", framed, cx - framed.width // 2, H - framed.height + 12)
        words = headline.split()
        badge_text = headline if sub or len(words) < 2 else " ".join(words[:-1])
        bw, bh, bx, by = 520, 230, (W - 520) // 2, 40
        d.shape("Title badge", "rect", bx, by, bw, bh, fill="#be1923", stroke="#ffffff", stroke_width=6, radius=34, glow="#3c8cff")
        size, txt, lh, n, _ = _fit_text(badge_text, bw - 70, bh - 50, 110, 2, stroke=3)
        d.text("Badge text", txt, bx + 35, by + (bh - size * lh * n) / 2, bw - 70, size, stroke_width=3, align="center", line_height=lh)
        word = sub or (words[-1] if len(words) > 1 else "")
        if word:
            size, txt, lh, n, _ = _fit_text(word, int(W * 0.7), 170, 200, 1, stroke=8)
            d.text("Bottom word", txt, (W - int(W * 0.7)) / 2, H - 24 - size * 1.15, int(W * 0.7), size, stroke_width=8, align="center", line_height=1.0)

    elif style == "banner":
        d.shape("Background", "rect", 0, 0, W, H, fill="#ececee", stroke="#ececee")
        size, txt, lh, n, _ = _fit_text(headline, int(W * 0.9), 170, 210, 1)
        d.text("Headline", txt, W * 0.05, 18, W * 0.9, size, fill="#aa121c", stroke_width=0, align="center", line_height=1.0)
        d.shape("Brush stroke", "ellipse", 60, 196, W - 120, 36, fill="#b9161e", stroke="#b9161e")
        order = [(1, int(W * 0.18), 0.74), (2, int(W * 0.82), 0.74), (0, int(W * 0.5), 0.80)] if len(group) >= 3 else [(0, int(W * 0.5), 0.80)]
        for idx, cx, hf in order:
            cut = ts._trim(group[idx][0])
            if idx == 2:
                cut = cut.transpose(Image.FLIP_LEFT_RIGHT)
            c = ts._scale_to_height(cut, int((H - 240) * hf / 0.8))
            if c.width > W * 0.34:
                c = c.resize((int(W * 0.34), int(c.height * W * 0.34 / c.width)), Image.LANCZOS)
            framed = _with_outline(c, 9)
            d.image(f"Person {idx + 1}", framed, cx - framed.width // 2, H - framed.height + 9)

    else:  # "bignumber" and "photo": big hook on the left, person on the right
        d.image("Background", _background(background, dark=False), 0, 0, opaque=True)
        d.shape("Left shade", "rect", 0, 0, W * 0.62, H, fill="#000000", stroke="#000000", opacity=0.45)
        cut = ts._trim(group[0][0])
        scale = min((H * 1.02) / cut.height, (W * 0.5) / cut.width)
        c = cut.resize((max(int(cut.width * scale), 1), max(int(cut.height * scale), 1)), Image.LANCZOS)
        framed = _with_outline(c, 12)
        d.image("Person", framed, W - c.width - 10 - 18, H - c.height + 6 - 18)
        import re
        m = re.search(r"[$]?\d[\d,.]*\s?(?:%|[KkMmBb]\b|\+)?[$]?", headline)
        hook = m.group(0).strip() if m else headline.split()[0]
        rest = " ".join((headline.replace(hook, "", 1) + " " + sub).split())
        box_w = int(W * 0.58)
        size, txt, lh, n, _ = _fit_text(hook, box_w, 300, 330, 1, stroke=10)
        d.text("Hook", txt, 50, 150, box_w, size, fill="#ffd234", stroke_width=10, line_height=1.0)
        if rest:
            size2, txt2, lh2, n2, _ = _fit_text(rest, box_w, 220, 150, 2, stroke=8)
            d.text("Sub text", txt2, 50, 150 + size * 1.0 + 10, box_w, size2, stroke_width=8, line_height=lh2)
    return d


def _filled(img: Image.Image, mask: Image.Image) -> Image.Image:
    """The picture with the masked area painted in from around it: the Magic eraser's model when installed, else OpenCV."""
    from app.services import magic_edit

    try:
        return magic_edit.inpaint(img, mask, grow=14)
    except Exception:  # noqa: BLE001 (model missing: the quick fill still gives a usable background)
        import cv2

        arr = np.array(img.convert("RGB"))[:, :, ::-1]
        hole = cv2.dilate((np.array(mask.convert("L")) > 127).astype(np.uint8) * 255, np.ones((15, 15), np.uint8))
        return Image.fromarray(cv2.inpaint(arr, hole, 7, cv2.INPAINT_TELEA)[:, :, ::-1])


def _headline_layers(d: Design, plan: dict, x: int, box_w: int) -> None:
    """The 2-4 big words, white with a black edge, and the optional second line in yellow, centred a little below the middle."""
    size, txt, lh, n, line_px = _fit_text(plan["headline"], box_w, int(H * 0.5), 170, 3, stroke=10)
    sub = plan.get("sub") or ""
    sub_fit = _fit_text(sub, box_w, int(H * 0.2), min(size, 120), 1, stroke=8) if sub else None
    total = line_px * n + (sub_fit[4] if sub_fit else 0)
    top = (H - total) / 2 + H * 0.06
    d.text("Headline", txt, x, top, box_w, size, stroke_width=10, line_height=lh, shadow=True)
    if sub_fit:
        d.text("Second line", sub_fit[1], x, top + line_px * n, box_w, sub_fit[0], fill="#ffd84d", stroke_width=8,
               line_height=sub_fit[2], shadow=True)


def story_design(picture: Image.Image, plan: dict) -> Design:
    """A realistic picture as layers: the background with the person painted out, the person as their own layer exactly where
    they were (so nothing looks different until something is moved), and the headline on the side away from them."""
    img = ts._boost(ts._cover(picture.convert("RGB"), W, H))
    d = Design()
    found = ts.person_in(img)
    if found:
        cut, box = found
        d.image("Background", _filled(img, cut.getchannel("A").point(lambda v: 255 if v > 40 else 0)), 0, 0, opaque=True)
        d.image("Person", cut.crop(box), box[0], box[1])
    else:
        d.image("Picture", img, 0, 0, opaque=True)
    x, box_w = ts.text_side(found[1] if found else None)
    _headline_layers(d, plan, x, box_w)
    return d


def story_designs(plan: dict, variants: int = 2) -> tuple[list[Design], str]:
    """(designs, source) for the realistic style. source "ai": pictures drawn for this topic. "stock": no AI picture could be
    made, so real photos are used instead: a person who fits the topic over a topic background, else the topic picture alone."""
    from app.services import image_prompt, photo_cutout

    pictures = ts.story_pictures(plan, variants)
    if pictures:
        return [story_design(p, plan) for p in pictures], "ai"
    try:
        return designs_for("photo", plan, variants), "stock"
    except RuntimeError:
        pass
    items = photo_cutout.search_photos(plan["bg_query"], "landscape", per_page=15)
    items = image_prompt.matching_stock(items, plan["request"]) if plan.get("request") else image_prompt.rank_stock(items, plan["bg_query"])
    photos = [im for im in ts._download_many(items[: variants + 2]) if im is not None][:variants]
    if not photos:
        raise RuntimeError("No picture for this topic could be found or made right now (the free AI image allowance is used up). "
                           "Try a different wording, or again later.")
    return [story_design(p, plan) for p in photos], "stock"


def split_image(img: Image.Image) -> Design:
    """Magic layers for a flat picture: the subject as its own layer over a
    background with the subject painted out. Text and graphics baked into the
    picture stay in the background (no text detection yet)."""
    import cv2

    from app.services import photo_cutout

    img = img.convert("RGB")
    scale = min(1.0, 1280 / max(img.size), 1280 / max(img.size))
    if scale < 1:
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    design = Design(img.width, img.height)
    cut = photo_cutout.cutout_person(img)
    alpha = np.array(cut.getchannel("A"))
    coverage = float((alpha > 40).mean())
    if coverage < 0.02:
        design.image("Background", img, 0, 0, opaque=True)
        return design

    mask = (alpha > 40).astype(np.uint8) * 255
    mask = cv2.dilate(mask, np.ones((15, 15), np.uint8))
    work = 640 / max(img.size)
    small = cv2.resize(np.array(img)[:, :, ::-1], None, fx=work, fy=work, interpolation=cv2.INTER_AREA) if work < 1 else np.array(img)[:, :, ::-1].copy()
    msmall = cv2.resize(mask, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
    filled = cv2.inpaint(small, msmall, 7, cv2.INPAINT_TELEA)
    filled = cv2.resize(filled, img.size, interpolation=cv2.INTER_CUBIC)[:, :, ::-1]
    soft = cv2.GaussianBlur(mask, (0, 0), 6)[..., None].astype(np.float32) / 255.0
    bg = (filled * soft + np.array(img) * (1 - soft)).astype(np.uint8)
    design.image("Background (subject removed)", Image.fromarray(bg), 0, 0, opaque=True)
    design.image("Subject", cut, 0, 0)
    return design


def designs_for(style: str, plan: dict, variants: int = 2) -> list[Design]:
    """Real stock photos (Pexels) cut out on the CPU and laid out as layers.
    Raises RuntimeError when no suitable photos can be found."""
    from app.services import image_prompt, photo_cutout

    need = {"reaction": 1, "duo": 2, "banner": 3, "bignumber": 1, "photo": 1}[style]
    pool = ts._real_people(plan, need * variants)
    if len(pool) < need:
        raise RuntimeError("Couldn't find suitable stock photos for this topic — try a different title.")
    backgrounds = image_prompt.rank_stock(photo_cutout.search_photos(plan["bg_query"], "landscape", per_page=15), plan["bg_query"])
    out: list[Design] = []
    for v in range(variants):
        group = [pool[(v * need + i) % len(pool)] for i in range(need)]
        bg = photo_cutout.download_image(backgrounds[v % len(backgrounds)]["url"]) if backgrounds else None
        out.append(build(style, plan, group, bg))
    return out
