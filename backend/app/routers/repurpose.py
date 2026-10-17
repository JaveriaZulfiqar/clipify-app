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

from app.celery_app import celery_app
from app.dependencies import get_current_user
from app.models import User
from app.services import storage
from app.tasks import repurpose_video

router = APIRouter()

MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500MB — a long-form source video, not a short clip


class UploadResponse(BaseModel):
    upload_key: str


class RepurposeStartRequest(BaseModel):
    upload_key: str


class RepurposeStartResponse(BaseModel):
    task_id: str
    status: str


class RepurposeTaskStatusResponse(BaseModel):
    task_id: str
    status: str  # PENDING | STARTED | SUCCESS | FAILURE
    projects: list[dict] | None = None
    error: str | None = None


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
    async_result = repurpose_video.delay(user_id=str(user.id), upload_key=data.upload_key)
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
    return RepurposeTaskStatusResponse(task_id=task_id, status=result.state)
