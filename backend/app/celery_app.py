import os
from celery import Celery
from celery.signals import task_failure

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
    # Scheduled publishes use `eta`. Redis hands an unacknowledged message to
    # another worker after `visibility_timeout` (default 1 hour), which would
    # run a publish scheduled further ahead more than once. 7 days covers any
    # realistic schedule; publish_video also claims its job atomically.
    broker_transport_options={"visibility_timeout": 7 * 24 * 3600},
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
        # Reads new viewer comments and writes the audience analysis. Every 6 hours, a few videos at a time (model quota).
        "analyze-published-videos": {
            "task": "app.tasks.analyze_published_videos",
            "schedule": 6 * 3600.0,
        },
    },
)


@task_failure.connect
def _mark_pipeline_job_failed_on_worker_loss(sender=None, task_id=None, exception=None, kwargs=None, **_):
    """Safety net for OOM/SIGKILL: a worker process killed mid-task never
    reaches the task's own try/except (the interpreter is torn down, not
    raised into), so assemble_video's except-block that sets
    PipelineJob.status = failed never runs — the row is left at "running"
    forever and the frontend polls a job that's already dead. This signal
    fires for every task failure Celery detects, including WorkerLostError,
    so it catches exactly the case the task's own error handling can't.
    Cheap to also run for exceptions the task already handled — same row,
    same terminal status, no-op in practice."""
    job_id = (kwargs or {}).get("job_id")
    if not job_id:
        return
    from app.database import SessionLocal
    from app.models import PipelineJob, PipelineStatus
    db = SessionLocal()
    try:
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job and job.status != PipelineStatus.failed:
            job.status = PipelineStatus.failed
            db.commit()
    finally:
        db.close()
