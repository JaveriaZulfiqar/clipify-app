"""Performance feedback loop — plain SQL retrieval, deliberately no
embeddings/pgvector. Ranks a user's own past published videos by their real
VideoMetrics performance and returns the top few as few-shot context for
script generation, so new scripts lean toward what's actually worked for
this creator before. No new infra: same Postgres tables already being
written by the hourly poll_all_published_videos task.
"""
import uuid

from sqlalchemy.orm import Session

from app.models import VideoMetrics, PublishJob, PublishStatus, Project, PipelineJob, Artifact, ArtifactType
from app.services import storage

# Below this many published+measured videos, "what's worked before" is too
# thin a sample to be signal rather than noise — callers should skip feedback
# context entirely rather than build a prompt section out of 1-2 data points.
MIN_PUBLISHED_FOR_FEEDBACK = 3


def _performance_score(m: VideoMetrics) -> float:
    return (m.views or 0) + (m.watch_time_seconds or 0) * 0.1


def get_top_performing_scripts(db: Session, user_id: uuid.UUID, limit: int = 3) -> list[dict]:
    """Returns up to `limit` {title, excerpt, views} dicts for this user's
    best-performing published videos, ranked by views + a small watch-time
    bonus — or [] if there isn't enough history yet."""
    published_jobs = (
        db.query(PublishJob)
        .join(Project, Project.id == PublishJob.project_id)
        .filter(Project.user_id == user_id, PublishJob.status == PublishStatus.published)
        .all()
    )
    if len(published_jobs) < MIN_PUBLISHED_FOR_FEEDBACK:
        return []

    jobs_by_id = {j.id: j for j in published_jobs}
    metrics = db.query(VideoMetrics).filter(VideoMetrics.publish_job_id.in_(jobs_by_id.keys())).all()
    if not metrics:
        return []

    # One row per publish job — the most recent poll snapshot is the
    # closest thing to "current" performance (VideoMetrics is append-only,
    # one row per hourly poll).
    latest_by_job: dict[uuid.UUID, VideoMetrics] = {}
    for m in metrics:
        current = latest_by_job.get(m.publish_job_id)
        if current is None or m.polled_at > current.polled_at:
            latest_by_job[m.publish_job_id] = m

    ranked = sorted(latest_by_job.items(), key=lambda kv: _performance_score(kv[1]), reverse=True)[:limit]

    results: list[dict] = []
    for job_id, m in ranked:
        job = jobs_by_id[job_id]
        project = db.query(Project).filter(Project.id == job.project_id).first()
        if project is None:
            continue
        pipeline_job = (
            db.query(PipelineJob).filter(PipelineJob.project_id == project.id)
            .order_by(PipelineJob.created_at.desc()).first()
        )
        if pipeline_job is None:
            continue
        script_artifact = (
            db.query(Artifact)
            .filter(Artifact.job_id == pipeline_job.id, Artifact.type == ArtifactType.script)
            .order_by(Artifact.version_number.desc())
            .first()
        )
        if script_artifact is None:
            continue
        try:
            script_text = storage.download_bytes(storage.key_from_storage_url(script_artifact.storage_url)).decode(errors="ignore")
        except Exception:
            continue
        results.append({"title": project.title, "excerpt": script_text.strip()[:400], "views": m.views or 0})
    return results
