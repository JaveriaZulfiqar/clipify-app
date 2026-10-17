"""Per-user rate limits for the endpoints that cost money or compute (script and hook generation, voice, renders, thumbnails, URL fetches).

Why: every one of these calls spends the free Groq / Pexels / Hugging Face quota or minutes of CPU. One user in a loop (or a leaked login) could exhaust
them for everyone. A fixed window per user and bucket, counted in Redis (shared by every process and surviving restarts); if Redis is unreachable the
counting falls back to a per-process sliding window, so the limit never disappears. Limits are generous for a person and strict for a script.
Use as a route dependency: `@router.post("/generate", dependencies=[Depends(limit("script", 30, 60))])`.
"""
import logging
import os
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException

from app.dependencies import get_current_user
from app.models import User

log = logging.getLogger("uvicorn.error")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_redis = None
_memory: dict[str, deque] = defaultdict(deque)


def _client():
    global _redis
    if _redis is None:
        import redis
        _redis = redis.from_url(REDIS_URL, socket_connect_timeout=0.4, socket_timeout=0.4)
    return _redis


def hit(key: str, max_calls: int, per_seconds: int, now: float | None = None) -> tuple[bool, float]:
    """Count one call. Returns (allowed, seconds until the window resets)."""
    now = time.time() if now is None else now
    try:
        window = int(now // per_seconds)
        k = f"rl:{key}:{window}"
        r = _client()
        n = r.incr(k)
        if n == 1:
            r.expire(k, per_seconds + 2)
        return n <= max_calls, per_seconds - (now % per_seconds)
    except Exception as e:  # noqa: BLE001 — Redis down: count in this process instead
        log.warning("rate limit: redis unavailable (%s), counting in memory", str(e)[:80])
        q = _memory[key]
        while q and now - q[0] > per_seconds:
            q.popleft()
        if len(q) >= max_calls:
            return False, per_seconds - (now - q[0])
        q.append(now)
        return True, 0.0


def limit(bucket: str, max_calls: int, per_seconds: int):
    def dependency(user: User = Depends(get_current_user)) -> None:
        allowed, retry = hit(f"{bucket}:{user.id}", max_calls, per_seconds)
        if not allowed:
            wait = int(retry) + 1
            raise HTTPException(status_code=429, detail=f"Too many requests. You can try again in {wait} seconds.", headers={"Retry-After": str(wait)})
    return dependency
