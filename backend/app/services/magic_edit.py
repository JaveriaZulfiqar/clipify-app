"""Magic Editor building blocks for the Image Studio: erase, select, lift.

Three open models, all run on the CPU through onnxruntime (no GPU, no paid API, nothing leaves the server):

  * LaMa ("big-lama", Apache-2.0)  fills a painted-over area with plausible background (inpainting)
  * MobileSAM (Apache-2.0)         turns one or two clicks into a mask of the thing that was clicked
  * both together                  "lift": cut the clicked thing out as its own layer and fill the hole it leaves

Files live in backend/models (ONNX, ~250 MB together). They are downloaded once by `scripts/get_magic_models.py`
and loaded lazily, so the app still starts if they are missing and the Studio says plainly that the tool is unavailable.

Honest limits (shown to the user in the Studio, not hidden):
  * LaMa works on a 512 x 512 square. We cut a window around the painted area, fill it, and paste back only inside
    the painted area, so a small object on a big picture keeps full sharpness; a very large area gets softer.
  * Inpainting invents texture. It is excellent on skies, walls, grass, floors and blurred backgrounds, and poor on
    faces, hands, text and regular patterns.
"""
import os
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MODELS_DIR = Path(os.getenv("MAGIC_MODELS_DIR", str(Path(__file__).resolve().parent.parent.parent / "models")))
LAMA_FILE = "lama_fp32.onnx"
SAM_ENCODER_FILE = "mobile_sam_image_encoder.onnx"
SAM_DECODER_FILE = "sam_mask_decoder_single.onnx"

LAMA_SIZE = 512
SAM_SIZE = 1024
MAX_POINTS = 8
MAX_SIDE = 2560          # the Studio never accepts bigger pictures (routers/studio.py)

_sessions: dict = {}
_lock = threading.Lock()
_embeddings: "OrderedDict[str, tuple]" = OrderedDict()   # a few recent pictures, so a second click costs ~0.1 s, not ~2 s
_EMB_KEEP = 4


class MagicEditUnavailable(RuntimeError):
    """A model file is missing or could not be loaded."""


def available() -> bool:
    return all((MODELS_DIR / f).exists() for f in (LAMA_FILE, SAM_ENCODER_FILE, SAM_DECODER_FILE))


def _session(file: str):
    with _lock:
        s = _sessions.get(file)
        if s is not None:
            return s
        path = MODELS_DIR / file
        if not path.exists():
            raise MagicEditUnavailable(f"The editing model {file} is not installed on this server.")
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = os.cpu_count() or 2
            s = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001
            raise MagicEditUnavailable(f"The editing model {file} could not be loaded: {str(e)[:120]}") from e
        _sessions[file] = s
        return s


def _binary(mask: Image.Image, size: tuple[int, int]) -> Image.Image:
    m = mask.convert("L")
    if m.size != size:
        m = m.resize(size, Image.BILINEAR)
    return m.point(lambda v: 255 if v > 127 else 0)


def _grow(mask: Image.Image, pixels: int) -> Image.Image:
    if pixels <= 0:
        return mask
    return mask.filter(ImageFilter.MaxFilter(2 * pixels + 1))


def _window(box: tuple[int, int, int, int], size: tuple[int, int]) -> tuple[int, int, int, int]:
    """The part of the picture LaMa sees: the painted box plus context, squared up whenever the picture is big enough."""
    W, H = size
    x0, y0, x1, y1 = box
    pad = int(max(x1 - x0, y1 - y0) * 0.75) + 48
    cx0, cy0, cx1, cy1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    side = max(cx1 - cx0, cy1 - cy0)
    if side <= min(W, H):
        left = min(max(0, round((cx0 + cx1) / 2 - side / 2)), W - side)
        top = min(max(0, round((cy0 + cy1) / 2 - side / 2)), H - side)
        return left, top, left + side, top + side
    return cx0, cy0, cx1, cy1


def inpaint(image: Image.Image, mask: Image.Image, grow: int = 6) -> Image.Image:
    """`image` with the white area of `mask` filled in from its surroundings. Pixels outside the (slightly grown) mask are untouched."""
    rgb = image.convert("RGB")
    hole = _grow(_binary(mask, rgb.size), grow)
    box = hole.getbbox()
    if box is None:
        return rgb
    win = _window(box, rgb.size)
    crop, crop_hole = rgb.crop(win), hole.crop(win)

    arr = np.asarray(crop.resize((LAMA_SIZE, LAMA_SIZE), Image.LANCZOS), dtype=np.float32) / 255.0
    msk = (np.asarray(crop_hole.resize((LAMA_SIZE, LAMA_SIZE), Image.NEAREST)) > 127).astype(np.float32)
    session = _session(LAMA_FILE)
    out = session.run(None, {"image": arr.transpose(2, 0, 1)[None].astype(np.float32), "mask": msk[None, None]})[0][0]
    out = out.transpose(1, 2, 0)
    if float(out.max()) <= 1.5:      # the export may return 0..1 or 0..255
        out = out * 255.0
    filled = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).resize(crop.size, Image.LANCZOS)

    feather = crop_hole.filter(ImageFilter.GaussianBlur(2))
    patched = Image.composite(filled, crop, feather)      # only inside the painted area; the rest of the window keeps its original sharpness
    result = rgb.copy()
    result.paste(patched, win[:2])
    return result


def _embedding(image: Image.Image, key: str | None):
    if key is not None and key in _embeddings:
        _embeddings.move_to_end(key)
        return _embeddings[key]
    rgb = image.convert("RGB")
    w, h = rgb.size
    scale = SAM_SIZE / max(w, h)
    # the exported encoder normalises and pads to 1024 x 1024 but does not resize, so the longest side must already be 1024
    small = rgb.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BILINEAR)
    emb = _session(SAM_ENCODER_FILE).run(None, {"input_image": np.asarray(small, dtype=np.float32)})[0]
    item = (emb, (h, w))
    if key is not None:
        _embeddings[key] = item
        while len(_embeddings) > _EMB_KEEP:
            _embeddings.popitem(last=False)
    return item


def select(image: Image.Image, points: list[tuple[float, float, int]], cache_key: str | None = None) -> Image.Image:
    """White-on-black mask of the thing under the clicks. `points` are (x, y, label) in picture pixels; label 1 = "this is part of it", 0 = "this is not"."""
    pts = points[:MAX_POINTS]
    if not pts or not any(p[2] == 1 for p in pts):
        raise ValueError("Click on the thing you want to select")
    emb, (h, w) = _embedding(image, cache_key)
    scale = SAM_SIZE / max(h, w)
    coords = np.array([[min(max(x, 0), w - 1) * scale, min(max(y, 0), h - 1) * scale] for x, y, _ in pts] + [[0.0, 0.0]], dtype=np.float32)
    labels = np.array([float(l) for _, _, l in pts] + [-1.0], dtype=np.float32)      # the trailing "padding" point SAM expects when there is no box
    masks = _session(SAM_DECODER_FILE).run(None, {
        "image_embeddings": emb,
        "point_coords": coords[None],
        "point_labels": labels[None],
        "mask_input": np.zeros((1, 1, 256, 256), dtype=np.float32),
        "has_mask_input": np.zeros(1, dtype=np.float32),
        "orig_im_size": np.array([h, w], dtype=np.float32),
    })[0]
    logits = np.asarray(masks).reshape(-1, masks.shape[-2], masks.shape[-1])[0]
    m = Image.fromarray(((logits > 0) * 255).astype(np.uint8))
    if m.size != (w, h):
        m = m.resize((w, h), Image.NEAREST)
    return m


def lift(image: Image.Image, mask: Image.Image, fill: bool = True) -> dict:
    """Cut the masked thing out as its own transparent layer. With `fill`, also return the picture with the hole filled in.

    Returns {"layer": RGBA cropped to the thing, "box": (x, y, w, h) in picture pixels, "background": RGB or None}."""
    rgb = image.convert("RGB")
    m = _binary(mask, rgb.size)
    box = m.getbbox()
    if box is None:
        raise ValueError("Nothing is selected")
    soft = m.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.0))   # pull in 1 px so the old background does not show as a fringe
    layer = rgb.convert("RGBA")
    layer.putalpha(soft)
    layer = layer.crop(box)
    return {
        "layer": layer,
        "box": (box[0], box[1], box[2] - box[0], box[3] - box[1]),
        "background": inpaint(rgb, m, grow=10) if fill else None,
    }


def _solid(mask: Image.Image) -> Image.Image:
    """Closes the pin-holes SAM leaves on shiny or patterned surfaces and fills holes fully inside the object,
    so a cut-out object does not come out speckled with see-through dots."""
    m = _binary(mask, mask.size)
    m = m.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))          # close small gaps
    w, h = m.size
    framed = Image.new("L", (w + 2, h + 2), 0)
    framed.paste(m, (1, 1))
    ImageDraw.floodfill(framed, (0, 0), 128)                                           # everything reachable from outside
    outside = framed.crop((1, 1, w + 1, h + 1)).point(lambda v: 255 if v == 128 else 0)
    return outside.point(lambda v: 0 if v else 255)


def cutout_main_object(image: Image.Image, crop: bool = True) -> dict:
    """Cuts out whatever sits in the middle of the picture, with no clicks: one "this" click in the centre and four "not this"
    clicks near the corners. Meant for a generated object on a plain background, or a photo with one clear subject.

    Returns {"layer": RGBA, "box": (x, y, w, h)}; with crop=False the layer keeps the full picture size (so a layer keeps its place)."""
    rgb = image.convert("RGB")
    w, h = rgb.size
    ix, iy = w * 0.04, h * 0.04
    points = [(w / 2, h / 2, 1), (ix, iy, 0), (w - ix, iy, 0), (ix, h - iy, 0), (w - ix, h - iy, 0)]
    mask = _solid(select(rgb, points))
    small = np.asarray(mask.resize((64, 64)), dtype=np.uint8)
    coverage = float((small > 127).mean())
    if coverage < 0.02 or coverage > 0.92:
        raise ValueError("Could not find one clear object in the middle of this picture. Use Magic edit and click the object instead.")
    if crop:
        res = lift(rgb, mask, fill=False)
        return {"layer": res["layer"], "box": res["box"]}
    soft = _binary(mask, rgb.size).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.0))
    layer = rgb.convert("RGBA")
    layer.putalpha(soft)
    return {"layer": layer, "box": (0, 0, w, h)}


def erase_transparent(image: Image.Image, mask: Image.Image) -> Image.Image:
    """For a layer that already has see-through areas (a cut-out person): erasing means making that part transparent, not inventing background."""
    rgba = image.convert("RGBA")
    m = _binary(mask, rgba.size).filter(ImageFilter.GaussianBlur(1.0))
    alpha = np.asarray(rgba.getchannel("A"), dtype=np.float32) * (1.0 - np.asarray(m, dtype=np.float32) / 255.0)
    rgba.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    return rgba


def has_transparency(image: Image.Image) -> bool:
    if image.mode not in ("RGBA", "LA"):
        return False
    lo, _ = image.getchannel("A").getextrema()
    return lo < 250
