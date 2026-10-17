"""Shared helper for writing versioned Artifact rows from script/voice/video
generation endpoints. One place that knows how a project's active PipelineJob
is found and how version numbers increment, so script.py, voice.py, and the
future video.py don't each reimplement it slightly differently.
"""
import uuid

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Project, PipelineJob, Artifact, ArtifactType, PipelineStage, PipelineStatus, User


def get_owned_project(db: Session, project_id: uuid.UUID, user: User) -> Project | None:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None or project.user_id != user.id:
        return None
    return project


def get_owned_job(db: Session, job_id: uuid.UUID, user: User) -> PipelineJob:
    job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found")
    project = get_owned_project(db, job.project_id, user)
    if project is None:
        raise HTTPException(status_code=403, detail="Not your project")
    return job


def get_or_create_job(db: Session, project: Project) -> PipelineJob:
    job = (
        db.query(PipelineJob)
        .filter(PipelineJob.project_id == project.id)
        .order_by(PipelineJob.created_at.desc())
        .first()
    )
    if job is None:
        job = PipelineJob(project_id=project.id, current_stage=PipelineStage.input, status=PipelineStatus.pending)
        db.add(job)
        db.flush()
    return job


def get_latest_video_artifact(db: Session, project: Project, platform: str | None) -> Artifact | None:
    """Shared by export.py (recaption/thumbnail/export-variant) and video.py
    (scene regeneration) — both need "the assembled video this project's
    other pipeline steps should treat as current" and previously each
    re-implemented this query slightly differently."""
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    query = db.query(Artifact).filter(
        Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly",
    )
    if platform:
        query = query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
    return query.order_by(Artifact.version_number.desc()).first()


def _next_version_number(db: Session, job_id: uuid.UUID, stage: str) -> int:
    last = (
        db.query(Artifact)
        .filter(Artifact.job_id == job_id, Artifact.stage == stage)
        .order_by(Artifact.version_number.desc())
        .first()
    )
    return (last.version_number + 1) if last else 1


def save_artifact(
    db: Session,
    job: PipelineJob,
    stage: str,
    artifact_type: ArtifactType,
    storage_url: str,
    metadata: dict | None = None,
    platform: str | None = None,
) -> Artifact:
    version = _next_version_number(db, job.id, stage)
    artifact = Artifact(
        job_id=job.id,
        stage=stage,
        type=artifact_type,
        version_number=version,
        storage_url=storage_url,
        metadata_json=metadata,
        platform=platform,
    )
    db.add(artifact)
    # Auxiliary artifacts (export variants, etc.) aren't a PipelineStage —
    # they're produced after the pipeline is already "done" and shouldn't
    # flip status back to "running", which is what unconditionally setting
    # it here used to do for every artifact regardless of stage.
    if stage in PipelineStage.__members__:
        job.current_stage = PipelineStage(stage)
        job.status = PipelineStatus.running
    db.commit()
    db.refresh(artifact)
    return artifact
