"""Thumbnail coach: plain-language feedback on a finished design, from checks that code can really make.

Inputs are the rendered picture and (optionally) the Studio design JSON, so text can be judged by its real size, not guessed from
pixels. Everything here is deterministic and explainable: the image checks of services/thumbnail_checks.py, the size and number of the
words on the picture, and (when the topic is known and the model is available) how well the picture matches the topic.

What it does NOT do: predict clicks. The page says so. The score is "how many of the known readability rules this design meets".
"""
import math

from app.services import thumbnail_checks, thumbnail_rank, thumbnail_relevance

FEED_WIDTH = 168            # px: how wide a thumbnail is drawn in a phone feed (same figure thumbnail_checks uses)
MIN_TEXT_PX_IN_FEED = 10    # text shorter than this is a smudge at feed size
GOOD_WORDS = 5              # 3-5 words read in a glance
MAX_WORDS = 8
RELEVANCE_GOOD, RELEVANCE_WEAK = 55.0, 35.0
FACE_SMALL = 0.12           # a face narrower than this share of the width is small in a feed

# plain wording for the image-check ids (thumbnail_checks.Problem.id)
_TIPS = {
    "dark": ("Too dark", "Raise the brightness of the picture layer; dark thumbnails vanish in a bright feed."),
    "washed-out": ("Washed out", "Lower the brightness or add contrast to the picture layer."),
    "flat": ("Low contrast", "Add contrast to the picture layer, or put the text on a dark box."),
    "soft": ("Looks soft", "Use a sharper picture; blurry thumbnails look low quality."),
    "weak-small": ("Disappears at phone size", "Make the subject bigger and the colours bolder: at feed size nothing stands out."),
    "face-cut": ("A face is cut off", "Move or shrink the picture so the whole face is inside the frame."),
    "badge-corner": ("Bottom-right corner is busy", "YouTube puts the video length there: keep text and faces out of that corner."),
    "mobile-size": ("File over 2 MB", "The YouTube phone app rejects thumbnails over 2 MB."),
    "aspect": ("Not a YouTube thumbnail shape", "YouTube thumbnails are 16:9 (Shorts covers 9:16). Change the shape in the Studio if this is for YouTube."),
    "too-small": ("Too small", "YouTube needs at least 640 px on the short side."),
    "blank": ("Almost one flat colour", "Add a picture or a shape; the design is nearly empty."),
}


def _text_layers(design: dict | None) -> list[dict]:
    layers = (design or {}).get("layers") or []
    return [l for l in layers if l.get("type") == "text" and l.get("visible", True) and str(l.get("text") or "").strip()]


def text_report(design: dict | None) -> dict:
    """Words on the picture and the smallest text as it would look in a phone feed. Empty when the design has no text."""
    texts = _text_layers(design)
    width = float((design or {}).get("width") or 0)
    if not texts or width <= 0:
        return {"words": 0, "smallest_px_in_feed": None, "needed_font_size": None}
    words = sum(len(str(l["text"]).split()) for l in texts)
    # a line of Anton-like type is about as tall as its font size; at feed size everything shrinks by FEED_WIDTH / design width
    smallest = min(float(l.get("fontSize") or 0) for l in texts)
    shrink = FEED_WIDTH / width
    return {
        "words": words,
        "smallest_px_in_feed": round(smallest * shrink, 1),
        "needed_font_size": math.ceil(MIN_TEXT_PX_IN_FEED / shrink),
    }


def _item(status: str, id_: str, title: str, tip: str) -> dict:
    return {"id": id_, "status": status, "title": title, "tip": tip}


def coach(png: bytes, design: dict | None = None, relevance_pct: float | None = None) -> dict:
    """{"score": 0-100, "label", "items": [{"id","status": good|warn|fix,"title","tip"}], "metrics": {...}, "note": str}"""
    report = thumbnail_checks.check_thumbnail(png)
    rd = report.to_dict()
    metrics = rd["metrics"]
    items: list[dict] = []

    for p in report.problems:
        title, tip = _TIPS.get(p.id, (p.id, p.detail))
        items.append(_item("fix" if p.level == "critical" else "warn", p.id, title, tip))

    seen = {p.id for p in report.problems}
    feed = float(metrics.get("contrast_at_feed_size") or 0)
    if "weak-small" not in seen and feed:
        items.append(_item("good", "feed-readable", "Stands out at phone size", f"Contrast at feed size is {feed:.0f} (20 or more is readable)."))
    if not ({"dark", "washed-out", "flat", "blank"} & seen) and metrics.get("contrast") is not None:
        items.append(_item("good", "tone-ok", "Brightness and contrast are healthy", "The picture is neither too dark nor washed out."))
    if "soft" not in seen and metrics.get("sharpness") is not None:
        items.append(_item("good", "sharp", "Sharp", "No blur detected."))

    faces = int(metrics.get("faces") or 0)
    ratio = metrics.get("largest_face_width_ratio")
    if faces and ratio is not None:
        if ratio < FACE_SMALL:
            items.append(_item("warn", "face-small", "The face is small", "Faces get attention when they fill a good part of the frame; zoom in on the face."))
        elif "face-cut" not in seen:
            items.append(_item("good", "face", "A clear face is visible", "People look at faces first."))

    txt = text_report(design)
    if txt["words"]:
        if txt["words"] > MAX_WORDS:
            items.append(_item("fix", "too-many-words", f"{txt['words']} words is too many", f"Keep the picture to {GOOD_WORDS} words or fewer; nobody reads a paragraph in a feed."))
        elif txt["words"] > GOOD_WORDS:
            items.append(_item("warn", "many-words", f"{txt['words']} words", f"{GOOD_WORDS} or fewer read at a glance."))
        else:
            items.append(_item("good", "few-words", f"{txt['words']} words: easy to read", "Short text is read in a glance."))
        if txt["smallest_px_in_feed"] is not None and txt["smallest_px_in_feed"] < MIN_TEXT_PX_IN_FEED:
            items.append(_item("fix", "text-small", "Text is too small for a phone",
                               f"Your smallest text is about {txt['smallest_px_in_feed']:.0f} px tall in a feed; make it at least {txt['needed_font_size']} (font size)."))
        elif txt["smallest_px_in_feed"] is not None:
            items.append(_item("good", "text-size", "Text is big enough for a phone", f"About {txt['smallest_px_in_feed']:.0f} px tall in a feed."))
    elif design is not None:
        items.append(_item("warn", "no-text", "No words on the picture", "A 2-4 word hook on the picture often helps people understand the video before they click."))

    if relevance_pct is not None:
        if relevance_pct >= RELEVANCE_GOOD:
            items.append(_item("good", "on-topic", "Matches your topic", f"The picture matches the topic ({relevance_pct:.0f}/100)."))
        elif relevance_pct >= RELEVANCE_WEAK:
            items.append(_item("warn", "topic-weak", "Only loosely matches your topic", f"Match is {relevance_pct:.0f}/100; show something the video is really about."))
        else:
            items.append(_item("fix", "off-topic", "Does not look like your topic", f"Match is {relevance_pct:.0f}/100; a viewer may feel misled."))

    technical = thumbnail_rank.score_report(rd)
    score = thumbnail_relevance.combine(technical, relevance_pct)
    score -= 6 * sum(1 for i in items if i["id"] in {"many-words", "no-text", "face-small"})
    score -= 12 * sum(1 for i in items if i["id"] in {"too-many-words", "text-small"})
    score = round(max(0.0, min(100.0, score)), 1)
    label = "Strong" if score >= 80 else "Good" if score >= 65 else "Needs work"
    order = {"fix": 0, "warn": 1, "good": 2}
    items.sort(key=lambda i: order[i["status"]])
    return {
        "score": score, "label": label, "technical": technical, "relevance": relevance_pct, "items": items,
        "metrics": {k: metrics.get(k) for k in ("width", "height", "contrast_at_feed_size", "sharpness", "faces")},
        "text": txt,
        "note": "These are readability checks a program can make. They do not predict clicks: only viewers can tell you that.",
    }
