"""Real pictures of the people and places a script names.

Stock footage cannot show a real person: a scene about Fawad Khan got a random man from Pexels. When the scene planner
(scene_plan.py) says a scene is about a named, well-known person, place, film or event, this looks the name up on Wikipedia and
uses the freely licensed photos of it from Wikimedia Commons, laid out for a 9:16 frame with a credit line.

Only Commons files are used (licence checked: Creative Commons, CC0 or public domain). Pictures stored on English Wikipedia
itself (film posters, logos) are "fair use" there and are NOT used. Any failure returns no pictures and the scene keeps its stock
footage, so this can never make a render fail.
"""
from __future__ import annotations

import html
import io
import logging
import re
import threading
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont

log = logging.getLogger(__name__)

API = "https://en.wikipedia.org/w/api.php"
REST = "https://en.wikipedia.org/api/rest_v1/page"
# Wikimedia asks automated clients to say who they are, or it rate-limits them hard (HTTP 429).
HEADERS = {"User-Agent": "Clipify/1.0 (https://65.2.157.71.nip.io; student final-year project) httpx"}
FRAME = (1080, 1920)
MAX_PICTURES = 3
FREE_LICENCES = ("cc", "public domain", "pd")
SKIP_FILE_WORDS = ("logo", "flag", "icon", "signature", "map", "seal", "coat_of_arms", "emblem", "symbol", "chart", "graph")

_cache: dict[str, list[Path]] = {}
_lock = threading.Lock()


def _tokens(name: str) -> set[str]:
    return {t for t in re.findall(r"[a-z]+", name.lower()) if len(t) >= 3}


def _page_title(client: httpx.Client, subject: str) -> str | None:
    r = client.get(API, params={"action": "query", "list": "search", "srsearch": subject, "srlimit": 1, "format": "json"})
    hits = r.json().get("query", {}).get("search", [])
    if not hits:
        return None
    title = hits[0]["title"]
    # The search returns the closest page even for a vague phrase; only accept it when it is clearly the thing named.
    if not (_tokens(subject) & _tokens(title)):
        return None
    return title


def _file_names(client: httpx.Client, title: str, subject: str) -> list[str]:
    """The page's own pictures: its lead picture first, then pictures whose file name mentions the subject."""
    r = client.get(f"{REST}/media-list/{title.replace(' ', '_')}")
    items = [i for i in r.json().get("items", []) if i.get("type") == "image" and i.get("title")]
    want = _tokens(subject)
    out: list[str] = []
    for n, it in enumerate(items):
        name = it["title"]
        low = name.lower()
        if not low.endswith((".jpg", ".jpeg", ".png", ".webp")) or any(w in low for w in SKIP_FILE_WORDS):
            continue
        if n == 0 or it.get("leadImage") or (want & _tokens(name)):
            out.append(name)
    return out[: MAX_PICTURES * 2]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))).strip()


def _file_infos(client: httpx.Client, file_names: list[str]) -> list[dict]:
    """Licence, credit and a 1080 px download link for several files in ONE request, in the order given; files that are not
    freely licensed Commons photos are left out."""
    if not file_names:
        return []
    r = client.get(API, params={
        "action": "query", "titles": "|".join(file_names), "prop": "imageinfo", "iiprop": "url|size|extmetadata",
        "iiurlwidth": 1080, "iiextmetadatafilter": "Artist|LicenseShortName", "format": "json",
    })
    data = r.json().get("query", {})
    renamed = {n["to"]: n["from"] for n in data.get("normalized", [])}
    by_name: dict[str, dict] = {}
    for page in data.get("pages", {}).values():
        if page.get("imagerepository") != "shared":       # stored on Wikipedia itself = fair use, not free
            continue
        info = (page.get("imageinfo") or [None])[0]
        if not info:
            continue
        meta = info.get("extmetadata") or {}
        licence = _clean((meta.get("LicenseShortName") or {}).get("value", ""))
        if not licence.lower().startswith(FREE_LICENCES):
            continue
        if min(info.get("width", 0), info.get("height", 0)) < 300:
            continue
        artist = _clean((meta.get("Artist") or {}).get("value", ""))[:40]
        name = renamed.get(page.get("title"), page.get("title"))
        by_name[name] = {"url": info.get("thumburl") or info.get("url"),
                         "credit": f"Photo: {artist + ', ' if artist else ''}{licence}, Wikimedia Commons"}
    return [by_name[n] for n in file_names if n in by_name]


def _font(size: int):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def compose(picture: Image.Image, credit: str, dest: Path) -> Path:
    """The whole picture (never cropped, so a face is not cut off) on a blurred, darkened copy of itself that fills the 9:16
    frame, with the credit line the licence asks for along the bottom."""
    w, h = FRAME
    pic = picture.convert("RGB")
    scale = max(w / pic.width, h / pic.height)
    bg = pic.resize((int(pic.width * scale) + 1, int(pic.height * scale) + 1))
    left, top = (bg.width - w) // 2, (bg.height - h) // 2
    bg = bg.crop((left, top, left + w, top + h)).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", FRAME, (0, 0, 0)), 0.45)
    fit = min((w - 60) / pic.width, (h * 0.72) / pic.height)
    fg = pic.resize((max(1, int(pic.width * fit)), max(1, int(pic.height * fit))), Image.LANCZOS)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    draw = ImageDraw.Draw(bg)
    font = _font(22)
    draw.text((w // 2, h - 70), credit[:110], font=font, fill=(235, 235, 235), anchor="ms")
    dest.parent.mkdir(parents=True, exist_ok=True)
    bg.save(dest, "JPEG", quality=90)
    return dest


def raw_pictures(subject: str, timeout: float = 12, limit: int = MAX_PICTURES) -> list[tuple[Image.Image, str]]:
    """Up to `limit` free (Commons, CC / public domain) photos of `subject` as (picture, credit line), uncropped."""
    subject = (subject or "").strip()
    if len(subject) < 3:
        return []
    out: list[tuple[Image.Image, str]] = []
    try:
        with httpx.Client(timeout=timeout, headers=HEADERS, follow_redirects=True) as client:
            title = _page_title(client, subject)
            if title:
                for info in _file_infos(client, _file_names(client, title, subject)):
                    if len(out) >= limit:
                        break
                    if not info["url"]:
                        continue
                    try:
                        picture = Image.open(io.BytesIO(client.get(info["url"]).content))
                        picture.load()
                    except Exception:  # noqa: BLE001
                        continue
                    out.append((picture, info["credit"]))
    except Exception as e:  # noqa: BLE001  (optional step)
        log.info("named pictures for %r failed: %s", subject, str(e)[:120])
    return out


def pictures_for(subject: str, work_dir: Path, timeout: float = 12) -> list[Path]:
    """Up to MAX_PICTURES ready-made 1080x1920 frames of `subject`, or [] when there is no free picture of it."""
    subject = (subject or "").strip()
    if len(subject) < 3:
        return []
    key = subject.lower()
    with _lock:
        if key in _cache:
            return [p for p in _cache[key] if p.exists()]
    slug = re.sub(r"[^a-z0-9]+", "_", key)[:40]
    out = [compose(picture, credit, Path(work_dir) / f"photo_{slug}_{n}.jpg")
           for n, (picture, credit) in enumerate(raw_pictures(subject, timeout))]
    with _lock:
        _cache[key] = out
    return out
