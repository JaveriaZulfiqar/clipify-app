"""Orders thumbnail candidates by technical quality and marks the strongest one as recommended.

This is NOT a model of what gets clicks. It turns the plain image checks (services/thumbnail_checks.py) into one number:
sharp, readable at phone-feed size, not too dark or washed out, no critical fault. Whether a person would click it is a separate
question that only real viewers can answer, so the page says "technically strongest", and every time a person taps a different
candidate by hand the choice is counted (`pick_stats`). That count is the evidence of whether this ordering agrees with people.
"""
from app.services import thumbnail_checks

WARN_PENALTY = 12.0
FEED_CONTRAST_FULL = 60.0     # contrast at 168 px wide that earns the full feed-readability points
SHARPNESS_FULL = 300.0        # Laplacian variance (on a 640 px copy) that earns the full sharpness points


def score_report(report: dict) -> float:
    """0-100 from a thumbnail_checks report (Result.to_dict())."""
    problems = report.get("problems", [])
    if any(p.get("level") == "critical" for p in problems):
        return 0.0
    m = report.get("metrics", {})
    warns = sum(1 for p in problems if p.get("level") == "warn")
    feed = min(float(m.get("contrast_at_feed_size") or 0.0), FEED_CONTRAST_FULL) / FEED_CONTRAST_FULL
    sharp = min(float(m.get("sharpness") or 0.0), SHARPNESS_FULL) / SHARPNESS_FULL
    return round(max(0.0, min(100.0, 60.0 + 20.0 * feed + 20.0 * sharp - WARN_PENALTY * warns)), 1)


def score_image(data: bytes) -> float:
    try:
        return score_report(thumbnail_checks.check_thumbnail(data).to_dict())
    except Exception:  # noqa: BLE001  (never a reason to fail a thumbnail)
        return 0.0


def recommended_index(scores: list[float]) -> int | None:
    """Index of the best score; the earlier one wins a tie. None for an empty list or when everything scored zero."""
    if not scores or max(scores) <= 0:
        return None
    return scores.index(max(scores))


def pick_stats(picks: list[bool]) -> dict:
    """`picks`: for each manual choice, whether the person chose the recommended candidate. Chance level depends on how many
    candidates there were, so the share is reported next to the count and no verdict is attached below 10 picks."""
    n = len(picks)
    agreed = sum(1 for p in picks if p)
    return {"manual_picks": n, "chose_recommended": agreed,
            "share": round(agreed / n, 3) if n else None, "enough_data": n >= 10}
