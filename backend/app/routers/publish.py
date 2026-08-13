import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Artifact, ArtifactType, Account, PublishJob, PublishStatus, PipelineJob
from app.services.artifacts import get_owned_project
from app.tasks import publish_video

router = APIRouter()


class PublishRequest(BaseModel):
    project_id: str
    account_id: str
    title: str
    description: str = ""
    watermark: bool = False


class PublishResponse(BaseModel):
    publish_job_id: str
    task_id: str
    status: str


class PublishStatusResponse(BaseModel):
    publish_job_id: str
    status: str
    platform: str
    external_url: str | None
    error_message: str | None


def _owned_publish_job(db: Session, job_id: uuid.UUID, user: User) -> PublishJob:
    job = db.query(PublishJob).filter(PublishJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Publish job not found")
    project = get_owned_project(db, job.project_id, user)
    if project is None:
        raise HTTPException(status_code=403, detail="Not your project")
    return job


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "publish"}


@router.post("", response_model=PublishResponse)
def start_publish(data: PublishRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        project_uuid = uuid.UUID(data.project_id)
        account_uuid = uuid.UUID(data.account_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id or account_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    account = db.query(Account).filter(Account.id == account_uuid).first()
    if account is None or account.user_id != user.id:
        raise HTTPException(status_code=404, detail="Connected account not found")

    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    video_artifact = (
        db.query(Artifact)
        # stage filter matters: "assembly" and "export" artifacts share
        # ArtifactType.video with independent per-stage version counters, so
        # type alone could publish an aspect-ratio export instead of the
        # actual assembled video.
        .filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly")
        .order_by(Artifact.version_number.desc())
        .first()
    )
    if video_artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")

    if account.platform not in ("youtube", "facebook"):
        raise HTTPException(status_code=400, detail="Unsupported platform on this account")

    publish_job = PublishJob(
        project_id=project.id,
        account_id=account.id,
        artifact_id=video_artifact.id,
        platform=account.platform,
        status=PublishStatus.pending,
        watermark=data.watermark,
        title=data.title,
        description=data.description,
    )
    db.add(publish_job)
    db.commit()
    db.refresh(publish_job)

    async_result = publish_video.delay(publish_job_id=str(publish_job.id))

    return PublishResponse(publish_job_id=str(publish_job.id), task_id=async_result.id, status="pending")


@router.get("/{publish_job_id}/status", response_model=PublishStatusResponse)
def get_publish_status(publish_job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _owned_publish_job(db, publish_job_id, user)
    return PublishStatusResponse(
        publish_job_id=str(job.id),
        status=job.status.value,
        platform=job.platform,
        external_url=job.external_url,
        error_message=job.error_message,
    )


@router.get("/project/{project_id}", response_model=list[PublishStatusResponse])
def list_project_publishes(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    jobs = (
        db.query(PublishJob)
        .filter(PublishJob.project_id == project.id)
        .order_by(PublishJob.created_at.desc())
        .all()
    )
    return [
        PublishStatusResponse(
            publish_job_id=str(j.id), status=j.status.value, platform=j.platform,
            external_url=j.external_url, error_message=j.error_message,
        )
        for j in jobs
    ]
