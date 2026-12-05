"""Long-form -> shorts repurposing (Phase 7). Upload a long video, get back
a handful of auto-extracted, captioned shorts — each one a normal Project
the rest of the app already knows how to preview/export/publish. See
app.services.highlight_detection and app.tasks.repurpose_video.
"""
import io
import uuid

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Artifact, PipelineJob, Project, User
from app.services import storage
from app.services.highlight_detection import group_clips
from app.tasks import repurpose_video

router = APIRouter()

MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500MB — a long-form source video, not a short clip


class UploadResponse(BaseModel):
    upload_key: str


class RepurposeStartRequest(BaseModel):
    upload_key: str
    file_name: str = ""


class RepurposeStartResponse(BaseModel):
    task_id: str
    status: str


class RepurposeTaskStatusResponse(BaseModel):
    task_id: str
    status: str  # PENDING | STARTED | PROGRESS | SUCCESS | FAILURE
    projects: list[dict] | None = None
    error: str | None = None
    step: str | None = None      # what it is doing now, e.g. "Making clip 2 of 5"
    done: int = 0
    total: int = 0


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "repurpose"}


@router.post("/upload", response_model=UploadResponse)
async def upload_source_video(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    if not file.content_type or not file.content_type.startswith("video/"):
        raise HTTPException(status_code=400, detail="Please upload a video file")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File is too large (500MB max)")
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="File is empty")
    storage.ensure_bucket()
    key = f"uploads/{user.id}/{uuid.uuid4()}.mp4"
    storage.upload_fileobj(io.BytesIO(data), key, content_type=file.content_type)
    return UploadResponse(upload_key=key)


@router.post("/start", response_model=RepurposeStartResponse)
def start_repurpose(data: RepurposeStartRequest, user: User = Depends(get_current_user)):
    # The key itself encodes ownership (uploads/{user_id}/...) — cheap
    # ownership check with no extra DB round-trip, same trust model as a
    # presigned URL's unguessable path.
    if not data.upload_key.startswith(f"uploads/{user.id}/"):
        raise HTTPException(status_code=403, detail="Not your upload")
    async_result = repurpose_video.delay(user_id=str(user.id), upload_key=data.upload_key, file_name=data.file_name[:200])
    return RepurposeStartResponse(task_id=async_result.id, status="pending")


@router.get("/task/{task_id}/status", response_model=RepurposeTaskStatusResponse)
def get_repurpose_status(task_id: str, user: User = Depends(get_current_user)):
    # Not project-scoped, same reasoning as export.py's task-status route —
    # a Celery task_id is an unguessable UUID minted only for the
    # requesting user in the first place.
    result = AsyncResult(task_id, app=celery_app)
    if result.state == "SUCCESS":
        return RepurposeTaskStatusResponse(task_id=task_id, status="SUCCESS", projects=result.result.get("projects"))
    if result.state == "FAILURE":
        return RepurposeTaskStatusResponse(task_id=task_id, status="FAILURE", error=str(result.info))
    if result.state == "PROGRESS" and isinstance(result.info, dict):
        i = result.info
        return RepurposeTaskStatusResponse(task_id=task_id, status="PROGRESS", projects=i.get("projects") or [], step=i.get("step"),
                                           done=int(i.get("done") or 0), total=int(i.get("total") or 0))
    return RepurposeTaskStatusResponse(task_id=task_id, status=result.state)


@router.get("/history")
def repurpose_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Every clip this person has cut from a long video, grouped by upload. The clips were always saved as projects; the page only
    kept the list in memory, so going back to it showed nothing and asked for the video again."""
    rows = (
        db.query(Artifact, Project)
        .join(PipelineJob, PipelineJob.id == Artifact.job_id)
        .join(Project, Project.id == PipelineJob.project_id)
        .filter(Project.user_id == user.id, Artifact.stage == "assembly")
        .order_by(Artifact.created_at.desc())
        .limit(300)
        .all()
    )
    clips = []
    for artifact, project in rows:
        meta = artifact.metadata_json or {}
        if meta.get("source") != "repurpose":
            continue
        clips.append({
            "project_id": str(project.id), "title": project.title, "reason": meta.get("reason") or "",
            "source_start": meta.get("source_start"), "source_end": meta.get("source_end"),
            "batch": meta.get("batch"), "file_name": meta.get("file_name") or "",
            "created_at": artifact.created_at.isoformat() if artifact.created_at else "",
        })
    return {"uploads": group_clips(clips)}
