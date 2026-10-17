"""Instant "as you type" topic suggestions, like the search box on YouTube or Google.

An AI model cannot answer in 100 ms, so the fast path is not a model: it asks the same autocomplete service the YouTube
search box uses (what real people are typing right now) and returns up to 8 completions in well under a second; repeated
prefixes come from a one-hour cache and return instantly. The slower AI "viral ideas" list stays as a second step.

Notes: the endpoint is unofficial and has no promised availability, so a failure just returns an empty list (the page
keeps working). Only a fixed host is contacted and nothing from the user except the typed prefix is sent. Suggestions
that touch sexual, hateful, self-harm or similar categories are removed (services/topic_safety.py).
"""
import logging
import time
from collections import defaultdict, deque

import httpx

from app.services import topic_safety

log = logging.getLogger("uvicorn.error")

URL = "https://suggestqueries.google.com/complete/search"
TTL = 3600
CACHE_MAX = 3000
MAX_RESULTS = 8
MIN_CHARS = 2

_cache: dict[tuple[str, str], tuple[float, list[str]]] = {}


async def autocomplete(prefix: str, lang: str = "en") -> list[str]:
    q = " ".join((prefix or "").split())[:80]
    blocked = topic_safety.check_rules(q)
    if len(q) < MIN_CHARS or (blocked and blocked.level == "block"):   # a hard-blocked prefix gets no suggestions
        return []
    key = (q.lower(), lang)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        async with httpx.AsyncClient(timeout=1.8) as client:
            r = await client.get(URL, params={"client": "firefox", "ds": "yt", "hl": lang, "q": q})
            r.raise_for_status()
            raw = r.json()[1]
    except Exception as e:  # noqa: BLE001
        log.info("autocomplete unavailable: %s", e)
        return []
    out = parse(raw, q)
    if len(_cache) >= CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[key] = (time.time(), out)
    return out


def parse(raw: list, typed: str) -> list[str]:
    seen, items = set(), []
    for s in raw:
        s = " ".join(str(s).split())
        k = s.lower()
        if s and k != typed.lower() and k not in seen:
            seen.add(k)
            items.append(s)
    return topic_safety.filter_suggestions(items)[:MAX_RESULTS]


class RateLimiter:
    """At most `limit` calls per `window` seconds per user — keeps one browser tab from hammering the upstream service."""

    def __init__(self, limit: int = 40, window: float = 10.0) -> None:
        self.limit, self.window = limit, window
        self.calls: dict[str, deque] = defaultdict(deque)

    def allow(self, who: str) -> bool:
        now = time.monotonic()
        q = self.calls[who]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True
