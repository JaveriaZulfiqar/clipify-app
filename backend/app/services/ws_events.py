"""Best-effort progress broadcast for long-running pipeline jobs. Celery
workers run sync code, so this uses the plain sync `redis` client (same
library already used for OAuth link tickets in accounts.py) rather than
`redis.asyncio` — the WebSocket route that reads these back is the async
side, in app/routers/ws.py.

A publish failure here must never break the actual pipeline task it's
reporting on — this is a UX nicety layered on top of the real Postgres
status writes, not a source of truth.
"""
import json
import os

import redis as redis_lib

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_redis_client = redis_lib.from_url(REDIS_URL, decode_responses=True)


def publish_progress(job_id: str, stage: str, message: str) -> None:
    try:
        _redis_client.publish(f"pipeline:{job_id}", json.dumps({"stage": stage, "message": message}))
    except Exception:
        pass
