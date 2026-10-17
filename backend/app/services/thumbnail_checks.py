"""Automatic checks for a finished thumbnail, using plain image processing (Pillow, NumPy, OpenCV). No model involved.

What deterministic code CAN judge: the file is a readable JPG/PNG, big enough, the right shape, not blank or too dark or
flat, not blurry, still has contrast when shrunk to the size of a phone feed, whether a face is present / large /
cut off by the edge, and whether the corner where YouTube draws the video-length badge is busy.
What it CANNOT judge: whether the picture is relevant, attractive, emotionally strong or likely to get clicks — that needs a
person (or real click data). `passed` therefore means "technically sound", never "effective".

Rules checked against https://support.google.com/youtube/answer/72431 (Oct 2026): JPG or PNG, 16:9 for videos and
9:16 for Shorts, at least 640 px on the short side, up to 2 MB on mobile uploads (50 MB desktop).
Thresholds below are heuristics chosen by hand, not trained or tuned on click data.
"""
import io
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

MIN_SIDE = 640
MOBILE_MAX_BYTES = 2 * 1024 * 1024
HARD_MAX_BYTES = 50 * 1024 * 1024
ASPECTS = {"16:9": 16 / 9, "9:16": 9 / 16}
ASPECT_TOLERANCE = 0.05
LUMA_RANGE = (25.0, 230.0)
MIN_CONTRAST = 28.0          # standard deviation of grey levels
BLANK_CONTRAST = 8.0
MIN_SHARPNESS = 60.0         # variance of the Laplacian on a 640 px wide copy
MIN_SMALL_CONTRAST = 20.0    # same contrast after shrinking to 168 px (how it looks in a phone feed)
BADGE_BOX = (0.80, 0.86, 1.0, 1.0)   # x0, y0, x1, y1 as fractions: where the duration badge sits on a 16:9 thumbnail
BADGE_BUSY = 0.22            # fraction of edge pixels in that corner above which text would likely collide


@dataclass
class Problem:
    level: str   # "critical" (do not use) | "warn" (usable, weaker)
    id: str
    detail: str


@dataclass
class Result:
    passed: bool = True
    problems: list[Problem] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"passed": self.passed, "problems": [p.__dict__ for p in self.problems], "metrics": self.metrics}

    @property
    def critical(self) -> bool:
        return any(p.level == "critical" for p in self.problems)


def _faces(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    try:
        import cv2
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        return [tuple(int(v) for v in f) for f in cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))]
    except Exception:  # noqa: BLE001  (OpenCV missing or cascade file absent: report no faces, never fail)
        return []


def _laplacian_var(gray: np.ndarray) -> float:
    try:
        import cv2
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())
    except Exception:  # noqa: BLE001
        g = gray.astype(np.float64)
        lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
        return float(lap.var())


def _edge_fraction(gray: np.ndarray) -> float:
    try:
        import cv2
        return float((cv2.Canny(gray, 100, 200) > 0).mean())
    except Exception:  # noqa: BLE001
        gx, gy = np.abs(np.diff(gray.astype(np.int16), axis=1))[:-1], np.abs(np.diff(gray.astype(np.int16), axis=0))[:, :-1]
        return float(((gx + gy) > 120).mean())


def check_thumbnail(data: bytes) -> Result:
    res = Result()
    m = res.metrics
    m["bytes"] = len(data)

    def add(level: str, id_: str, detail: str) -> None:
        res.problems.append(Problem(level, id_, detail))
        if level == "critical":
            res.passed = False                       # warnings are listed but do not fail a thumbnail

    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img = img.convert("RGB")
    except Exception:  # noqa: BLE001
        add("critical", "unreadable", "The file is not a readable image.")
        return res
    w, h = img.size
    m.update(width=w, height=h, format=fmt)
    if fmt not in ("JPEG", "PNG"):
        add("critical", "format", f"YouTube accepts JPG or PNG, this is {fmt}.")
    if len(data) > HARD_MAX_BYTES:
        add("critical", "too-big", "Larger than YouTube's 50 MB limit.")
    elif len(data) > MOBILE_MAX_BYTES:
        add("warn", "mobile-size", "Over 2 MB: YouTube's mobile app rejects thumbnails above 2 MB.")

    ratio = w / h
    name, target = min(ASPECTS.items(), key=lambda kv: abs(ratio / kv[1] - 1))
    m["aspect"] = name
    if abs(ratio / target - 1) > ASPECT_TOLERANCE:
        add("critical", "aspect", f"Shape {w}x{h} is neither 16:9 nor 9:16.")
    if (w if name == "16:9" else h) < MIN_SIDE:
        add("critical", "too-small", f"Below YouTube's minimum of {MIN_SIDE} px.")

    gray = np.array(img.convert("L"))
    small = np.array(img.convert("L").resize((640, max(1, round(640 * h / w)))))
    luma, contrast = float(gray.mean()), float(gray.std())
    m.update(mean_brightness=round(luma, 1), contrast=round(contrast, 1))
    if contrast < BLANK_CONTRAST:
        add("critical", "blank", "The image is almost one flat colour.")
    elif luma < LUMA_RANGE[0]:
        add("warn", "dark", "Very dark: it will vanish in a bright feed.")
    elif luma > LUMA_RANGE[1]:
        add("warn", "washed-out", "Very bright or washed out.")
    elif contrast < MIN_CONTRAST:
        add("warn", "flat", "Low contrast: little separates subject from background.")

    sharp = _laplacian_var(small)
    m["sharpness"] = round(sharp, 1)
    if sharp < MIN_SHARPNESS and contrast >= BLANK_CONTRAST:
        add("warn", "soft", "Looks soft or blurry.")

    tiny = np.array(img.convert("L").resize((168, max(1, round(168 * h / w)))))
    m["contrast_at_feed_size"] = round(float(tiny.std()), 1)
    if tiny.std() < MIN_SMALL_CONTRAST and contrast >= BLANK_CONTRAST:
        add("warn", "weak-small", "At phone-feed size almost nothing stands out.")

    faces = _faces(small)
    m["faces"] = len(faces)
    if faces:
        x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
        sw, sh = small.shape[1], small.shape[0]
        m["largest_face_width_ratio"] = round(fw / sw, 3)
        if x <= 2 or y <= 2 or x + fw >= sw - 2 or y + fh >= sh - 2:
            add("warn", "face-cut", "A face touches the edge of the picture and looks cropped.")

    if name == "16:9":
        x0, y0, x1, y1 = BADGE_BOX
        corner = small[int(y0 * small.shape[0]):, int(x0 * small.shape[1]):]
        busy = _edge_fraction(corner)
        m["badge_corner_edges"] = round(busy, 3)
        if busy > BADGE_BUSY:
            add("warn", "badge-corner", "The bottom-right corner is busy; YouTube's length badge will cover it.")
    return res


def filter_candidates(items: list[tuple[str, bytes]]) -> tuple[list[tuple[str, bytes]], dict[str, dict]]:
    """Drops candidates with a critical problem (but never all of them) and returns each one's report, keyed by label."""
    reports = {label: check_thumbnail(b) for label, b in items}
    kept = [(label, b) for label, b in items if not reports[label].critical]
    return (kept or items[:1]), {k: v.to_dict() for k, v in reports.items()}
