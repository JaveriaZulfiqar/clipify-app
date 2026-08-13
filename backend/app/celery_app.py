import os
from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "clipify",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["app.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    worker_max_tasks_per_child=50,
    # Video assembly (Phase 2) is the reason for these — the load test showed
    # even a ~36s clip can take double-digit minutes on CPU-only, memory-
    # constrained infra. Generous but bounded: a stuck render shouldn't hang
    # a worker slot forever.
    task_soft_time_limit=1800,  # 30 min — task gets a chance to clean up
    task_time_limit=2100,       # 35 min — hard kill if it ignores the soft limit
    # Phase 5 — the first genuinely recurring job. Runs inside the same
    # worker process (celery -A app.celery_app worker -B) rather than a
    # separate beat container — one more container isn't worth it at this
    # scale, and this task is cheap (a handful of HTTP calls, no rendering).
    beat_schedule={
        "poll-published-video-stats": {
            "task": "app.tasks.poll_all_published_videos",
            "schedule": 3600.0,  # hourly
        },
    },
)
