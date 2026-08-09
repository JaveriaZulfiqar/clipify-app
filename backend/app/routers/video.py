import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, PipelineJob, Artifact, ArtifactType
from app.services.artifacts import get_owned_project, get_or_create_job
from app.tasks import assemble_video

router = APIRouter()


class VideoAssembleRequest(BaseModel):
    project_id: str
    style: str | None = None  # falls back to the project's latest script style
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    zoom: bool = True


class VideoAssembleResponse(BaseModel):
    job_id: str
    task_id: str
    status: str


class VideoStatusResponse(BaseModel):
    job_id: str
    status: str
    current_stage: str


def _get_owned_job(db: Session, job_id: uuid.UUID, user: User) -> PipelineJob:
    job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Video job not found")
    project = get_owned_project(db, job.project_id, user)
    if project is None:
        raise HTTPException(status_code=403, detail="Not your project")
    return job


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "video"}


@router.post("/assemble", response_model=VideoAssembleResponse)
def assemble(
    data: VideoAssembleRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    job = get_or_create_job(db, project)

    voice_artifact = (
        db.query(Artifact)
        .filter(Artifact.job_id == job.id, Artifact.type == ArtifactType.voice)
        .order_by(Artifact.version_number.desc())
        .first()
    )
    if voice_artifact is None:
        raise HTTPException(
            status_code=400,
            detail="This project has no voiceover yet — generate one before assembling video",
        )

    style = data.style
    if not style:
        script_artifact = (
            db.query(Artifact)
            .filter(Artifact.job_id == job.id, Artifact.type == ArtifactType.script)
            .order_by(Artifact.version_number.desc())
            .first()
        )
        style = (script_artifact.metadata_json or {}).get("style", "storytelling") if script_artifact else "storytelling"

    async_result = assemble_video.delay(
        job_id=str(job.id),
        style=style,
        platform=project.platform,
        brightness=data.brightness,
        contrast=data.contrast,
        saturation=data.saturation,
        zoom=data.zoom,
    )

    return VideoAssembleResponse(job_id=str(job.id), task_id=async_result.id, status="queued")


@router.get("/{job_id}/status", response_model=VideoStatusResponse)
def get_status(job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _get_owned_job(db, job_id, user)
    return VideoStatusResponse(job_id=str(job.id), status=job.status.value, current_stage=job.current_stage.value)
