"""What people are searching for around a topic, for the script-idea step.

Two sources, each allowed to fail without hurting the other:

  1. YouTube's search suggestions (the words people really type into YouTube's search box, ranked by how often they are searched).
     Free, no key, and the server can reach it. This is the dependable one.
  2. Google Trends "related searches" through pytrends, an unofficial client. Google blocks it for a while after the first few
     requests from a cloud address (HTTP 429), so it is cached, tried once with a short retry, and skipped for ten minutes after
     it fails.

An empty string is returned when neither gave anything: the caller then tells the person the ideas are not based on live data.
Nothing here is invented. If a source gave no terms, the section is left out.
"""
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path
from urllib.parse import quote

import httpx

from app.services import regions

log = logging.getLogger("uvicorn.error")

GEO = os.getenv("TRENDS_GEO", "PK")              # ISO country code: where the audience is
CACHE_DIR = Path(os.getenv("TRENDS_CACHE_DIR", "/tmp/clipify_trends"))
CACHE_TTL_SECONDS = 6 * 3600                      # trends move slowly; this also keeps us under Google's limits
BLOCKED_FOR_SECONDS = 30 * 60                     # after Google Trends refuses us, do not ask again for a while
GOOGLE_TRENDS_BUDGET = 6                          # seconds the slow, unofficial source may take before the answer goes out without it
SUGGEST_URL = "https://suggestqueries.google.com/complete/search"
# Different openings of the same topic bring up different real searches ("fitness" vs "how fitness", "best fitness", ...).
SUGGEST_VARIANTS = ["{q}", "{q} how", "best {q}", "why {q}", "{q} vs"]
MAX_TERMS = 12


def _cache_path(key: str) -> Path:
    safe = "".join(c if c.isalnum() else "_" for c in key.lower())[:80]
    return CACHE_DIR / f"{safe}.json"


def _cache_get(key: str):
    try:
        p = _cache_path(key)
        data = json.loads(p.read_text())
        if time.time() - data["at"] < data["ttl"]:
            return data["value"]
    except Exception:  # noqa: BLE001  (no file, unreadable, expired shape: all mean "not cached")
        pass
    return None


def _cache_put(key: str, value, ttl: int = CACHE_TTL_SECONDS) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _cache_path(key).write_text(json.dumps({"at": time.time(), "ttl": ttl, "value": value}))
    except Exception as e:  # noqa: BLE001
        log.warning("trends cache not written: %s", e)


def _http_get_json(url: str, params: dict):
    r = httpx.get(url, params=params, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return json.loads(r.text)


def _suggest_one(pattern: str, query: str, geo: str) -> list:
    try:
        data = _http_get_json(SUGGEST_URL, {"client": "firefox", "ds": "yt", "hl": regions.language(geo.upper()), "gl": geo.lower(),
                                            "q": pattern.format(q=query.strip())})
        return data[1] if isinstance(data, list) and len(data) > 1 else []
    except Exception as e:  # noqa: BLE001
        log.warning("YouTube suggestions failed for %r: %s", pattern, e)
        return []


def youtube_suggestions(query: str, geo: str = GEO) -> list[str]:
    """Real YouTube search completions for the topic, most-searched first, without duplicates and without the bare topic.
    The openings are asked at the same time (five requests one after another cost about 3 s; together about 0.6 s); the order of
    the result is still the order of SUGGEST_VARIANTS."""
    seen: set[str] = set()
    out: list[str] = []
    base = query.strip().lower()
    with ThreadPoolExecutor(max_workers=len(SUGGEST_VARIANTS)) as pool:
        batches = list(pool.map(lambda pattern: _suggest_one(pattern, query, geo), SUGGEST_VARIANTS))
    for items in batches:
        for term in items:
            t = str(term).strip()
            if t and t.lower() != base and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
    return out[:MAX_TERMS]


def _pytrends_related(query: str, geo: str) -> dict:
    from pytrends.request import TrendReq
    pt = TrendReq(hl="en-US", tz=300, timeout=(5, 10))
    pt.build_payload([query], timeframe="now 7-d", gprop="youtube", geo=geo)
    rel = pt.related_queries().get(query) or {}

    def col(name):
        df = rel.get(name)
        return [] if df is None or getattr(df, "empty", True) else [str(x) for x in df["query"].tolist()]
    return {"top": col("top"), "rising": col("rising")}


def google_trends_related(query: str, geo: str = GEO) -> dict:
    """{"top": [...], "rising": [...]} from Google Trends (YouTube searches, last 7 days). Empty lists when Google gives nothing
    or refuses; a refusal is remembered so the next requests skip straight past it."""
    if _cache_get("blocked"):
        return {"top": [], "rising": []}
    cached = _cache_get(f"gt_{geo}_{query}")
    if cached is not None:
        return cached
    result = None
    try:
        result = _pytrends_related(query, geo)
    except Exception as e:  # noqa: BLE001
        refused = "429" in str(e) or "TooManyRequests" in type(e).__name__
        log.warning("Google Trends failed (%s): %s", "refused" if refused else "error", str(e)[:120])
        if refused:
            # Measured from the server: every request is refused, and retrying after a pause only added 2.5 s to every answer.
            _cache_put("blocked", True, BLOCKED_FOR_SECONDS)
    if result is None:
        return {"top": [], "rising": []}
    if not (result["top"] or result["rising"]) and geo:
        # Small countries often have too little volume for a 7-day YouTube table; the world-wide one is a fair second try.
        try:
            result = _pytrends_related(query, "")
        except Exception:  # noqa: BLE001
            pass
    if result["top"] or result["rising"]:
        _cache_put(f"gt_{geo}_{query}", result)
    return result


def fetch(query: str, geo: str = GEO) -> str:
    """Text for the language model: what is being searched around `query`. "" when no source had anything."""
    q = (query or "").strip()
    if not q:
        return ""
    cached = _cache_get(f"fetch_{geo}_{q}")
    if cached:
        return cached
    # Both sources at once; Google Trends (unofficial, often refused) may take at most GOOGLE_TRENDS_BUDGET seconds.
    pool = ThreadPoolExecutor(max_workers=2)
    try:
        f_sug, f_rel = pool.submit(youtube_suggestions, q, geo), pool.submit(google_trends_related, q, geo)
        suggestions = f_sug.result()
        try:
            related = f_rel.result(timeout=GOOGLE_TRENDS_BUDGET)
        except FutureTimeout:
            log.warning("Google Trends did not answer within %ds; continuing without it", GOOGLE_TRENDS_BUDGET)
            related = {"top": [], "rising": []}
    finally:
        pool.shutdown(wait=False)
    lines = []
    if suggestions:
        lines.append(f"People are searching YouTube for (region {geo}): " + "; ".join(suggestions))
    if related["rising"]:
        lines.append("Rising related searches this week (Google Trends): " + "; ".join(related["rising"][:8]))
    if related["top"]:
        lines.append("Most-searched related terms this week (Google Trends): " + "; ".join(related["top"][:8]))
    text = "\n".join(lines)
    if text:
        _cache_put(f"fetch_{geo}_{q}", text)
    return text


YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
CHART_TTL_SECONDS = 3600


async def youtube_chart(access_token: str, geo: str, limit: int = 12) -> list[str]:
    """Titles on YouTube's own "most popular" chart for a country, right now (official Data API, one quota unit). This is the one source
    that is truly "what is trending in <country> today"; it covers all categories, so the model is told it is a general chart.
    Best effort: any refusal gives an empty list. The chart is the same for everyone in a country, so it is cached for an hour."""
    geo = geo.upper()
    cached = _cache_get(f"chart_{geo}")
    if cached is not None:
        return cached
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(YOUTUBE_VIDEOS_URL, headers={"Authorization": f"Bearer {access_token}"}, params={
                "part": "snippet", "chart": "mostPopular", "regionCode": geo, "maxResults": min(max(limit, 1), 50)})
    except httpx.HTTPError as e:
        log.warning("YouTube chart failed: %s", str(e)[:100])
        return []
    if r.status_code != 200:
        log.warning("YouTube chart refused (%s): %s", r.status_code, r.text[:150])
        return []
    titles = [str(i.get("snippet", {}).get("title", "")).strip() for i in r.json().get("items", [])]
    titles = [t for t in titles if t][:limit]
    if titles:
        _cache_put(f"chart_{geo}", titles, CHART_TTL_SECONDS)
    return titles


def chart_text(titles: list[str], geo: str) -> str:
    """The chart as a data block for the model ('' when there is none)."""
    if not titles:
        return ""
    return f"Most popular on YouTube today in {regions.name(geo.upper())} (a general chart across all categories): " + "; ".join(titles)
