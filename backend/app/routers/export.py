"""Module 9 export surface. Script text and audio-only export need no new
code here — Phase 1's GET /projects/{id}/versions/{artifact_id}/download
already serves any artifact type (script/voice/video) as a direct download.
The one genuinely new capability is re-cropping an assembled video into a
cross-posting aspect ratio (square, landscape) beyond the default 9:16.
"""
import io
import uuid

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Artifact, ArtifactType, PipelineJob
from app.services import storage
from app.services.artifacts import get_owned_project, get_or_create_job, save_artifact
from app.services.thumbnail import generate_thumbnail, THUMBNAIL_CONFIGURED
from app.services.visual_effects import EXPORT_ASPECT_FILTERS
from app.tasks import export_video_variant

router = APIRouter()


class ExportVariantRequest(BaseModel):
    project_id: str
    aspect_ratio: str  # "1:1" | "16:9" | "9:16"


class ExportVariantResponse(BaseModel):
    task_id: str
    status: str


class ExportTaskStatusResponse(BaseModel):
    task_id: str
    status: str  # PENDING | STARTED | SUCCESS | FAILURE
    artifact_id: str | None = None
    error: str | None = None


class ThumbnailRequest(BaseModel):
    project_id: str
    prompt: str


class ThumbnailResponse(BaseModel):
    artifact_id: str
    storage_url: str
    preview_url: str


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "export"}


@router.get("/aspect-ratios")
def list_aspect_ratios():
    return {"aspect_ratios": list(EXPORT_ASPECT_FILTERS.keys())}


@router.post("/video-variant", response_model=ExportVariantResponse)
def export_video(data: ExportVariantRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if data.aspect_ratio not in EXPORT_ASPECT_FILTERS:
        raise HTTPException(status_code=400, detail=f"Unsupported aspect ratio: {data.aspect_ratio}")

    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    video_artifact = (
        db.query(Artifact)
        .filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly")
        .order_by(Artifact.version_number.desc())
        .first()
    )
    if video_artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")

    async_result = export_video_variant.delay(
        artifact_id=str(video_artifact.id), aspect_ratio=data.aspect_ratio,
    )
    return ExportVariantResponse(task_id=async_result.id, status="pending")


@router.get("/task/{task_id}/status", response_model=ExportTaskStatusResponse)
def get_export_task_status(task_id: str, user: User = Depends(get_current_user)):
    # Not project-scoped like other endpoints — a Celery task_id is an
    # unguessable UUID minted only for the requesting user in the first
    # place, same trust model as a presigned S3 URL.
    result = AsyncResult(task_id, app=celery_app)
    if result.state == "SUCCESS":
        return ExportTaskStatusResponse(task_id=task_id, status="SUCCESS", artifact_id=result.result.get("artifact_id"))
    if result.state == "FAILURE":
        return ExportTaskStatusResponse(task_id=task_id, status="FAILURE", error=str(result.info))
    return ExportTaskStatusResponse(task_id=task_id, status=result.state)


@router.post("/thumbnail", response_model=ThumbnailResponse)
async def create_thumbnail(data: ThumbnailRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not THUMBNAIL_CONFIGURED:
        raise HTTPException(
            status_code=501,
            detail="Thumbnail generation is not configured yet — REPLICATE_API_TOKEN is unset.",
        )
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        image_bytes = await generate_thumbnail(data.prompt)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))

    job = get_or_create_job(db, project)
    storage.ensure_bucket()
    key = f"thumbnail/{user.id}/{job.id}/{uuid.uuid4()}.png"
    storage_url = storage.upload_fileobj(io.BytesIO(image_bytes), key, content_type="image/png")
    artifact = save_artifact(db, job, "thumbnail", ArtifactType.thumbnail, storage_url, metadata={"prompt": data.prompt})

    preview_url = storage.presigned_url(key, expires_in=3600)
    return ThumbnailResponse(artifact_id=str(artifact.id), storage_url=storage_url, preview_url=preview_url)
