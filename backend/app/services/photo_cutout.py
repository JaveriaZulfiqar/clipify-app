"""Real-photo building blocks for thumbnails — no image generation, no GPU, no
quota: search Pexels for photos and cut a person out of one on the CPU.

The cutout uses U^2-Net (human segmentation, ONNX, ~176 MB, downloaded once
into backend/models) through onnxruntime, a few seconds per photo on 2 CPUs.
"""
import os
import urllib.request
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageFilter

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx"
MODEL_PATH = Path(os.getenv("U2NET_MODEL", str(Path(__file__).resolve().parent.parent.parent / "models" / "u2net_human_seg.onnx")))
_session = None


def search_photos(query: str, orientation: str, per_page: int = 12, page: int = 1) -> list[dict]:
    """Pexels photo search -> [{url, width, height, alt}] (url = a ~940px 'large' rendition; alt = Pexels' own description of the
    photo, used by image_prompt to check that a photo shows what was asked for)."""
    if not PEXELS_API_KEY or not query.strip():
        return []
    try:
        resp = httpx.get(
            "https://api.pexels.com/v1/search",
            params={"query": query[:100], "orientation": orientation, "per_page": per_page, "page": page, "size": "large"},
            headers={"Authorization": PEXELS_API_KEY}, timeout=20,
        )
        resp.raise_for_status()
        # Landscape pictures fill a whole 1280-wide thumbnail: the 940 px rendition looked soft once scaled up, so take the 2x one.
        size = "large2x" if orientation == "landscape" else "large"
        return [{"url": p["src"].get(size) or p["src"]["large"], "width": p["width"], "height": p["height"], "alt": p.get("alt") or ""}
                for p in resp.json().get("photos", [])]
    except Exception:
        return []


def download_image(url: str) -> Image.Image | None:
    try:
        resp = httpx.get(url, timeout=30, follow_redirects=True)
        resp.raise_for_status()
        import io

        return Image.open(io.BytesIO(resp.content)).convert("RGB")
    except Exception:
        return None


def face_width_ratio(image: Image.Image) -> float:
    """Width of the largest frontal face as a fraction of the image width
    (0.0 if none / OpenCV unavailable) — used to prefer photos where the
    person's face is big and clearly visible."""
    try:
        import cv2

        arr = np.array(image.convert("L"))
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = cascade.detectMultiScale(arr, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
        return float(max((f[2] for f in faces), default=0)) / image.width
    except Exception:
        return 0.0


def face_boxes(image: Image.Image) -> list[tuple[int, int, int, int]]:
    """Every frontal face (x, y, w, h), largest first; [] if none or OpenCV is unavailable."""
    try:
        import cv2

        arr = np.array(image.convert("L"))
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = cascade.detectMultiScale(arr, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
        return sorted(((int(x), int(y), int(w), int(h)) for x, y, w, h in faces), key=lambda f: -f[2])
    except Exception:
        return []


def face_box(image: Image.Image) -> tuple[int, int, int, int] | None:
    """(x, y, w, h) of the largest frontal face, or None."""
    try:
        import cv2

        arr = np.array(image.convert("L"))
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = cascade.detectMultiScale(arr, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
        if len(faces) == 0:
            return None
        x, y, w, h = max(faces, key=lambda f: f[2])
        return int(x), int(y), int(w), int(h)
    except Exception:
        return None


def _get_session():
    global _session
    if _session is None:
        import onnxruntime as ort

        if not MODEL_PATH.exists():
            MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = MODEL_PATH.with_suffix(".part")
            urllib.request.urlretrieve(MODEL_URL, tmp)
            tmp.rename(MODEL_PATH)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = os.cpu_count() or 2
        _session = ort.InferenceSession(str(MODEL_PATH), opts, providers=["CPUExecutionProvider"])
    return _session


def cutout_person(image: Image.Image) -> Image.Image:
    """RGBA copy of `image` with everything but the person made transparent."""
    session = _get_session()
    rgb = image.convert("RGB")
    arr = np.asarray(rgb.resize((320, 320), Image.LANCZOS), dtype=np.float32)
    arr = arr / max(float(arr.max()), 1e-6)
    arr = (arr - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([0.229, 0.224, 0.225], dtype=np.float32)
    out = session.run(None, {session.get_inputs()[0].name: arr.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
    out = (out - out.min()) / (out.max() - out.min() + 1e-8)
    mask = Image.fromarray((out * 255).astype(np.uint8)).resize(rgb.size, Image.LANCZOS)
    mask = mask.point(lambda v: 0 if v < 40 else min(255, int((v - 40) * 255 / 175)))  # firm up the edges
    rgba = rgb.convert("RGBA")
    rgba.putalpha(mask.filter(ImageFilter.GaussianBlur(1.2)))
    return rgba
