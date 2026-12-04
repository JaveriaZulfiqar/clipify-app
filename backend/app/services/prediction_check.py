"""Did the prediction come true? Compares what the model said about each published video with what the video actually earned.

The estimate is recomputed from the inputs saved with the publish record (title, length, hour, weekday), so it is exactly what the
model would have said at publish time. "Actual" is how the video's views compare with this person's own usual video (the median of
their other mature videos), put in the same three buckets the model uses: below / near / above.

Honesty rules, all visible in the output:
  * a video younger than MATURE_HOURS is "too early": views are still arriving;
  * with fewer than MIN_PEERS mature videos there is no "usual" to compare with, so no verdict is given;
  * the agreement rate is only shown as a rate after MIN_FOR_RATE compared videos; before that the page says there are too few.
Pure functions: the router gathers the rows.
"""
import math
import statistics
from datetime import datetime, timezone

from app.services import performance_model

MATURE_HOURS = 48
MIN_PEERS = 3
MIN_FOR_RATE = 8
CHANCE = 1 / 3          # three buckets: guessing would agree about a third of the time


def _age_hours(published_at: datetime | None, now: datetime) -> float | None:
    if published_at is None:
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return (now - published_at).total_seconds() / 3600


def compare(rows: list[dict], now: datetime | None = None, predictor=None) -> dict:
    """rows: [{"id", "title", "platform", "published_at": datetime|None, "views": int|None, "features": dict|None}]"""
    now = now or datetime.now(timezone.utc)
    predictor = predictor or performance_model.predict
    mature_views = [r["views"] for r in rows if r.get("views") is not None and (_age_hours(r["published_at"], now) or 0) >= MATURE_HOURS]
    usual = statistics.median(mature_views) if len(mature_views) >= MIN_PEERS else None

    out = []
    for r in rows:
        f = r.get("features") or {}
        age = _age_hours(r["published_at"], now)
        item = {"publish_job_id": str(r["id"]), "title": r.get("title"), "platform": r.get("platform"),
                "published_at": r["published_at"].isoformat() if r.get("published_at") else None,
                "age_hours": round(age, 1) if age is not None else None, "views": r.get("views"),
                "predicted": None, "predicted_factor": None, "actual": None, "actual_factor": None, "status": "no_prediction"}
        if r.get("title") and f:
            try:
                p = predictor(r["title"], f.get("duration_s"), f.get("hour_utc"), f.get("weekday_utc"))
            except Exception:  # noqa: BLE001
                p = {"available": False}
            if p.get("available"):
                item["predicted"], item["predicted_factor"] = p["bucket"], p.get("factor_vs_usual")
                if r.get("views") is None:
                    item["status"] = "no_numbers"
                elif age is None or age < MATURE_HOURS:
                    item["status"] = "too_early"
                elif usual is None or usual <= 0:
                    item["status"] = "waiting_for_peers"
                else:
                    lift = math.log10(max(r["views"], 1) / usual)
                    item["actual"] = performance_model.bucket(lift)
                    item["actual_factor"] = round(10 ** lift, 2)
                    item["status"] = "matched" if item["actual"] == item["predicted"] else "missed"
        out.append(item)

    compared = [i for i in out if i["status"] in ("matched", "missed")]
    agreed = sum(1 for i in compared if i["status"] == "matched")
    if len(compared) >= MIN_FOR_RATE:
        note = f"{agreed} of {len(compared)} predictions were in the right group (guessing would be right about 1 in 3)."
    elif compared:
        note = f"Only {len(compared)} video(s) compared so far: too few to say whether the model works for you. It needs about {MIN_FOR_RATE}."
    elif len(mature_views) < MIN_PEERS:
        note = f"Needs at least {MIN_PEERS} videos older than {MATURE_HOURS} hours with numbers, to know what a usual video of yours earns."
    else:
        note = "No video has both a prediction and enough time to earn views yet."
    return {"rows": out, "summary": {"compared": len(compared), "agreed": agreed, "usual_views": usual,
                                     "rate": round(agreed / len(compared), 2) if len(compared) >= MIN_FOR_RATE else None,
                                     "needed": MIN_FOR_RATE, "chance": round(CHANCE, 2), "note": note}}
