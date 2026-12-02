"""What was known about a video at the moment it was published, saved with the publish record.

The prediction model (services/performance_model.py) is trained on other people's videos. To improve it with this app's own use, every
published video needs its inputs kept next to the numbers it later earns: the title, the length, when it went out, how the chosen
thumbnail scored, and the opening line. This module builds that snapshot; routers/publish.py stores it in publish_jobs.features.

Everything here is best effort and pure: missing inputs become None, and nothing in it can stop a publish.
"""
import re
from datetime import datetime, timezone


def first_sentence(script_text: str, max_chars: int = 200) -> str | None:
    """The opening line of a script: its first sentence, skipping blank lines and stage directions such as [pause] or (music)."""
    for line in (script_text or "").splitlines():
        if line.lstrip().startswith("#"):
            continue                      # a heading names a section, it is not spoken
        line = re.sub(r"[\[(][^\])]*[\])]", " ", line)
        line = re.sub(r"^[#*\-\s\d.]+", "", line).strip()
        if not line:
            continue
        match = re.match(r"(.+?[.!?])(\s|$)", line)
        return (match.group(1) if match else line)[:max_chars].strip() or None
    return None


def _number(value) -> float | None:
    try:
        return None if value is None else round(float(value), 3)
    except (TypeError, ValueError):
        return None


def build_features(
    title: str,
    duration_s: float | None,
    thumbnail_meta: dict | None,
    script_text: str | None,
    goes_out_at: datetime | None,
) -> dict:
    """`goes_out_at` is the scheduled time, or now for an immediate publish. Hour and weekday are stored in UTC, the same clock the
    model's training data and /analytics/predict use."""
    when = goes_out_at.astimezone(timezone.utc) if goes_out_at is not None and goes_out_at.tzinfo else goes_out_at
    thumb = thumbnail_meta or {}
    return {
        "title_chars": len(title or ""),
        "title_words": len((title or "").split()),
        "duration_s": _number(duration_s),
        "hour_utc": when.hour if when else None,
        "weekday_utc": when.weekday() if when else None,
        "scheduled": bool(goes_out_at and goes_out_at > datetime.now(timezone.utc)),
        "thumbnail_source": thumb.get("source"),
        "thumbnail_technical": _number(thumb.get("technical")),
        "thumbnail_relevance": _number(thumb.get("relevance")),
        "thumbnail_was_recommended": thumb.get("recommended"),
        "thumbnail_manual_pick": bool(thumb.get("manual_pick")),
        "opening_line": first_sentence(script_text or ""),
    }
