"""Is the system healthy? Small, fast checks of everything a video depends on.

`/health` (routers/health.py) says only "the API answers". `/health/deep` runs these checks and reports ok / degraded / down, so an
operator (or deploy/monitor.sh on a timer) can see which part is broken instead of finding out when a render fails. Nothing here
returns a secret: only names, ok/fail, short reasons and numbers.
"""
import os
import shutil
import time

DISK_WARN_PERCENT = 85
DISK_FAIL_PERCENT = 95
QUEUE_WARN = 5            # waiting jobs; one worker, one render at a time


def _timed(fn):
    start = time.monotonic()
    try:
        detail = fn()
        return {"ok": True, "detail": detail or "", "ms": round((time.monotonic() - start) * 1000)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"{type(e).__name__}: {str(e)[:120]}", "ms": round((time.monotonic() - start) * 1000)}


def check_database():
    from sqlalchemy import text
    from app.database import engine
    with engine.connect() as c:
        c.execute(text("SELECT 1"))


def check_redis():
    import redis
    redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_connect_timeout=2, socket_timeout=2).ping()


def check_storage():
    from app.services import storage
    storage._client().head_bucket(Bucket=storage.S3_BUCKET_NAME)


def check_worker():
    from app.celery_app import celery_app
    replies = celery_app.control.inspect(timeout=1.5).ping() or {}
    if not replies:
        raise RuntimeError("no worker answered")
    return f"{len(replies)} worker(s)"


def queue_length() -> int | None:
    try:
        import redis
        return int(redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_timeout=2).llen("celery"))
    except Exception:  # noqa: BLE001
        return None


def disk_percent(path: str = "/") -> float:
    u = shutil.disk_usage(path)
    return round(u.used / u.total * 100, 1)


def summarize(checks: dict[str, dict], disk: float | None, queue: int | None) -> dict:
    """Pure: the overall verdict from the individual results.
    down     = the database, Redis or storage is unreachable, or the disk is nearly full: videos cannot be made
    degraded = the worker is not answering, the disk is getting full or many jobs are waiting: slow or stuck, but the site opens
    ok       = everything answers"""
    problems: list[str] = []
    status = "ok"
    for name in ("database", "redis", "storage"):
        if name in checks and not checks[name]["ok"]:
            status = "down"
            problems.append(f"{name}: {checks[name]['detail']}")
    if disk is not None and disk >= DISK_FAIL_PERCENT:
        status = "down"
        problems.append(f"disk {disk}% full")
    if status != "down":
        if "worker" in checks and not checks["worker"]["ok"]:
            status = "degraded"
            problems.append(f"worker: {checks['worker']['detail']}")
        if disk is not None and disk >= DISK_WARN_PERCENT:
            status = "degraded"
            problems.append(f"disk {disk}% full")
        if queue is not None and queue >= QUEUE_WARN:
            status = "degraded"
            problems.append(f"{queue} jobs waiting")
    return {"status": status, "problems": problems}


def run_all() -> dict:
    from app.services import llm_provider
    checks = {
        "database": _timed(check_database), "redis": _timed(check_redis),
        "storage": _timed(check_storage), "worker": _timed(check_worker),
    }
    try:
        disk = disk_percent()
    except Exception:  # noqa: BLE001
        disk = None
    queue = queue_length()
    out = summarize(checks, disk, queue)
    out.update({
        "checks": checks, "disk_percent": disk, "queue_length": queue,
        "language_model": {
            "groq_configured": bool(llm_provider.groq_key()),
            "fallback_configured": llm_provider.fallback_config() is not None,
            "calls_this_run": dict(llm_provider.stats),
        },
        "checked_at": int(time.time()),
    })
    return out
