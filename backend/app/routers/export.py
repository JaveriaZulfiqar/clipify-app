"""Module 9 export surface. Script text and audio-only export need no new
code here — Phase 1's GET /projects/{id}/versions/{artifact_id}/download
already serves any artifact type (script/voice/video) as a direct download.
The one genuinely new capability is re-cropping an assembled video into a
cross-posting aspect ratio (square, landscape) beyond the default 9:16.
"""
import asyncio
import io
import uuid

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.database import get_db
from app.dependencies import get_current_user
from app.services import rate_limit
from app.models import User, Artifact, ArtifactType, PipelineJob, Project
from app.services import image_prompt, storage, thumbnail_rank, thumbnail_brief, thumbnail_relevance
from app.services.artifacts import chosen_thumbnail, get_owned_project, get_or_create_job, save_artifact, get_latest_video_artifact as _latest_video_artifact
from app.services.thumbnail import generate_thumbnail, generate_thumbnail_candidates, generate_thumbnail_title
from app.services.thumbnail_styles import STYLES as THUMBNAIL_STYLES, generate_styled_thumbnails
from app.services.visual_effects import (
    EXPORT_ASPECT_FILTERS, CAPTION_POSITIONS, CAPTION_STYLES, CAPTION_FONTS, DEFAULT_CAPTION_FONT,
)
from app.tasks import export_video_variant, recaption_video

router = APIRouter()


def _latest_script_text(db: Session, project, platform: str | None) -> str:
    """Reads the actual script content server-side rather than trusting
    whatever the frontend happens to have cached — Export is several pages
    downstream of Script Engine, and a stale/empty client-side project.script
    (e.g. after navigating in fresh, or an older project from a previous
    session) was silently producing a generic "Watch This" thumbnail title
    with no visible error, since the frontend had nothing real to send."""
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    query = db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.script)
    if platform:
        query = query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
    artifact = query.order_by(Artifact.version_number.desc()).first()
    if artifact is None:
        return ""
    try:
        return storage.download_bytes(storage.key_from_storage_url(artifact.storage_url)).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _video_bytes_for_thumbnail(video_artifact: Artifact) -> bytes:
    """Prefers the pre-caption "graded.mp4" sibling assemble_video saves
    alongside final.mp4 — pulling a frame from final.mp4 instead would grab
    whatever caption text was already burned into the video at that
    timestamp, which then collides with the thumbnail's own prompt text
    overlay. Falls back to final.mp4 for videos assembled before this sibling
    file existed."""
    key = storage.key_from_storage_url(video_artifact.storage_url)
    if key.endswith("final.mp4"):
        graded_key = key[: -len("final.mp4")] + "graded.mp4"
        try:
            return storage.download_bytes(graded_key)
        except Exception:
            pass
    return storage.download_bytes(key)


class ExportVariantRequest(BaseModel):
    project_id: str
    aspect_ratio: str  # "1:1" | "16:9" | "9:16"
    platform: str | None = None  # which platform's assembled video, for a "both" project


class ExportVariantResponse(BaseModel):
    task_id: str
    status: str


class ExportTaskStatusResponse(BaseModel):
    task_id: str
    status: str  # PENDING | STARTED | SUCCESS | FAILURE
    artifact_id: str | None = None
    error: str | None = None
    checks: dict | None = None  # scene-regeneration consistency report


class ThumbnailRequest(BaseModel):
    project_id: str
    # Optional — left blank, the title is auto-written from script_text via
    # Groq (generate_thumbnail_title). Typing one here always overrides that.
    prompt: str = ""
    script_text: str = ""
    platform: str | None = None  # which platform this thumbnail is for, for a "both" project


class ThumbnailResponse(BaseModel):
    artifact_id: str
    storage_url: str
    title: str = ""


class ThumbnailCandidateItem(BaseModel):
    artifact_id: str
    storage_url: str
    source: str = "frame"  # "frame", "ai" (generated background) or "template:<split|bignum|beforeafter>"
    score: float | None = None        # rank score 0-100: technical quality, and topic match when available. Not a click prediction
    technical: float | None = None    # technical quality alone (sharp, readable at feed size, no critical fault)
    relevance: float | None = None    # how well the picture matches the video's topic (CLIP), None when that model could not run
    recommended: bool = False         # the strongest candidate of this batch by `score`


class ThumbnailCandidatesResponse(BaseModel):
    candidates: list[ThumbnailCandidateItem]
    title: str


class ThumbnailSelectRequest(BaseModel):
    project_id: str
    artifact_id: str
    manual: bool = False   # true when the person tapped it; false for the automatic first attach (those are not counted as a choice)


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

    platform = project.platform if project.platform != "both" else data.platform
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    video_query = db.query(Artifact).filter(
        Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly",
    )
    if platform:
        video_query = video_query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
    video_artifact = video_query.order_by(Artifact.version_number.desc()).first()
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
        return ExportTaskStatusResponse(task_id=task_id, status="SUCCESS", artifact_id=result.result.get("artifact_id"), checks=result.result.get("checks"))
    if result.state == "FAILURE":
        return ExportTaskStatusResponse(task_id=task_id, status="FAILURE", error=str(result.info))
    return ExportTaskStatusResponse(task_id=task_id, status=result.state)


@router.post("/thumbnail", response_model=ThumbnailResponse, dependencies=[Depends(rate_limit.limit("thumb", 40, 3600))])
async def create_thumbnail(data: ThumbnailRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    platform = project.platform if project.platform != "both" else data.platform

    # Feeds the FFmpeg fallback (see thumbnail.py) a real frame from this
    # project's assembled video — only needed when there's no Replicate
    # token to generate a thumbnail from the prompt text alone.
    video_bytes = None
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    video_query = db.query(Artifact).filter(
        Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly",
    )
    if platform:
        video_query = video_query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
    video_artifact = video_query.order_by(Artifact.version_number.desc()).first()
    if video_artifact is not None:
        video_bytes = _video_bytes_for_thumbnail(video_artifact)

    script_text = data.script_text.strip() or _latest_script_text(db, project, platform)
    title = data.prompt.strip() or await generate_thumbnail_title(script_text, project.title)

    try:
        image_bytes = await generate_thumbnail(title, video_bytes)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))

    job = get_or_create_job(db, project)
    storage.ensure_bucket()
    key = f"thumbnail/{user.id}/{job.id}/{uuid.uuid4()}.png"
    storage_url = storage.upload_fileobj(io.BytesIO(image_bytes), key, content_type="image/png")
    artifact = save_artifact(db, job, "thumbnail", ArtifactType.thumbnail, storage_url, metadata={"prompt": title}, platform=platform)

    # No presigned MinIO/S3 URL handed to the browser here — on a real
    # deploy that host is only reachable from the server itself (see
    # storage.download_bytes' docstring), which is exactly why the preview
    # was rendering blank. The frontend fetches the image the same way it
    # already fetches the source video preview: through the existing
    # authenticated /projects/{id}/versions/{artifact_id}/download route.
    return ThumbnailResponse(artifact_id=str(artifact.id), storage_url=storage_url, title=title)


@router.post("/thumbnail/candidates", response_model=ThumbnailCandidatesResponse, dependencies=[Depends(rate_limit.limit("thumb", 40, 3600))])
async def create_thumbnail_candidates(data: ThumbnailRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Multi-frame picker — renders one candidate per
    thumbnail.CANDIDATE_FRACTIONS instead of committing to a single
    algorithmically-picked frame (see generate_thumbnail_from_frame's
    fixed-0.15 default, which was a coin flip on relevance). Each candidate
    is saved as its own thumbnail Artifact so the frontend can preview them
    through the existing authenticated download route; whichever one the
    user picks gets "promoted" to latest by /thumbnail/select below.
    """
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    platform = project.platform if project.platform != "both" else data.platform

    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    video_query = db.query(Artifact).filter(
        Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly",
    )
    if platform:
        video_query = video_query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
    video_artifact = video_query.order_by(Artifact.version_number.desc()).first()
    if video_artifact is None:
        raise HTTPException(
            status_code=400,
            detail="This project has no assembled video yet — candidate thumbnails are real frames pulled from it",
        )
    video_bytes = _video_bytes_for_thumbnail(video_artifact)
    script_text = data.script_text.strip() or _latest_script_text(db, project, platform)
    brief = await thumbnail_brief.make_brief(script_text, project.title)
    typed = data.prompt.strip()
    title = typed or brief["headline"]
    # What the person typed is what the AI picture shows, as a real photograph at real size; without it the brief's subject
    # (from the script). "simple jerrycan" once got a picture planned from the script instead.
    if typed:
        ai_prompt = await image_prompt.prompt_for(typed)
    elif brief["subject"]:
        ai_prompt = image_prompt.photo_prompt(brief["subject"] + (f", {brief['mood']} mood" if brief["mood"] else ""))
    else:
        ai_prompt = None

    try:
        clean_pics: dict = {}
        candidates = await generate_thumbnail_candidates(video_bytes, title, script_text, image_prompt=ai_prompt, clean_out=clean_pics)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))

    job = get_or_create_job(db, project)
    storage.ensure_bucket()
    technical = [thumbnail_rank.score_image(b) for _, b in candidates]
    # measured on the text-free pictures: CLIP reads words burned into an image, which would reward the headline itself
    relevance = await asyncio.to_thread(thumbnail_relevance.relevance, [clean_pics.get(label, b) for label, b in candidates], typed or brief["subject"] or title)
    scores = [thumbnail_relevance.combine(t, relevance[i] if relevance else None) for i, t in enumerate(technical)]
    best = thumbnail_rank.recommended_index(scores)
    items: list[ThumbnailCandidateItem] = []
    for i, (label, image_bytes) in enumerate(candidates):
        key = f"thumbnail/{user.id}/{job.id}/{uuid.uuid4()}.png"
        storage_url = storage.upload_fileobj(io.BytesIO(image_bytes), key, content_type="image/png")
        source = "ai" if label == "ai" else label if label.startswith("template:") else "frame"
        artifact = save_artifact(
            db, job, "thumbnail", ArtifactType.thumbnail, storage_url,
            metadata={"prompt": title, "candidate": True, "source": source, "seek_fraction": label,
                      "score": scores[i], "technical": technical[i], "relevance": relevance[i] if relevance else None,
                      "recommended": i == best},
            platform=platform,
        )
        items.append(ThumbnailCandidateItem(artifact_id=str(artifact.id), storage_url=storage_url, source=source,
                                            score=scores[i], technical=technical[i], relevance=relevance[i] if relevance else None,
                                            recommended=(i == best)))

    return ThumbnailCandidatesResponse(candidates=items, title=title)


class StyledThumbnailRequest(BaseModel):
    project_id: str
    style: str  # a key of thumbnail_styles.STYLES
    prompt: str = ""  # thumbnail title; blank = written from the script
    script_text: str = ""
    platform: str | None = None


@router.get("/thumbnail/styles")
def list_thumbnail_styles():
    return {"styles": [{"key": k, **v} for k, v in THUMBNAIL_STYLES.items()]}


@router.post("/thumbnail/styled", response_model=ThumbnailCandidatesResponse, dependencies=[Depends(rate_limit.limit("thumb", 40, 3600))])
async def create_styled_thumbnails(data: StyledThumbnailRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Style-driven thumbnails (thumbnail_styles.py): realistic, topic-
    specific images composed in the chosen layout. Unlike the frame candidates
    above this needs no assembled video — only the topic/script."""
    if data.style not in THUMBNAIL_STYLES:
        raise HTTPException(status_code=400, detail=f"Unknown thumbnail style: {data.style}")
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")
    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    platform = project.platform if project.platform != "both" else data.platform
    script_text = data.script_text.strip() or _latest_script_text(db, project, platform)
    title = data.prompt.strip() or await generate_thumbnail_title(script_text or project.title, project.title)
    try:
        images = await generate_styled_thumbnails(data.style, title, script_text, request=data.prompt.strip())
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))

    job = get_or_create_job(db, project)
    storage.ensure_bucket()
    items: list[ThumbnailCandidateItem] = []
    scores = [thumbnail_rank.score_image(b) for b in images]
    best = thumbnail_rank.recommended_index(scores)
    for i, image_bytes in enumerate(images):
        key = f"thumbnail/{user.id}/{job.id}/{uuid.uuid4()}.png"
        storage_url = storage.upload_fileobj(io.BytesIO(image_bytes), key, content_type="image/png")
        artifact = save_artifact(
            db, job, "thumbnail", ArtifactType.thumbnail, storage_url,
            metadata={"prompt": title, "candidate": True, "source": f"style:{data.style}", "score": scores[i], "recommended": i == best},
            platform=platform,
        )
        items.append(ThumbnailCandidateItem(artifact_id=str(artifact.id), storage_url=storage_url, source=f"style:{data.style}",
                                            score=scores[i], recommended=(i == best)))
    return ThumbnailCandidatesResponse(candidates=items, title=title)


@router.post("/thumbnail/select", response_model=ThumbnailResponse)
def select_thumbnail_candidate(data: ThumbnailSelectRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Promotes one candidate to the version everything else (publish's
    thumbnail-attach step, pipeline stage view, ProjectVersions) treats as
    "the" thumbnail — every one of those already just queries for the
    latest thumbnail Artifact, so this only needs to create a new Artifact
    row pointing at the chosen candidate's already-uploaded image, no
    re-render or re-upload."""
    try:
        project_uuid = uuid.UUID(data.project_id)
        artifact_uuid = uuid.UUID(data.artifact_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    candidate = db.query(Artifact).filter(
        Artifact.id == artifact_uuid, Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.thumbnail,
    ).first()
    if candidate is None:
        raise HTTPException(status_code=404, detail="Thumbnail candidate not found")

    job = get_or_create_job(db, project)
    metadata = dict(candidate.metadata_json or {})
    metadata["candidate"] = False
    if data.manual and "recommended" in metadata:
        metadata["manual_pick"] = True      # counted in /export/thumbnail/pick-stats: did the person agree with the ranking?
    artifact = save_artifact(
        db, job, "thumbnail", ArtifactType.thumbnail, candidate.storage_url,
        metadata=metadata, platform=candidate.platform,
    )
    return ThumbnailResponse(artifact_id=str(artifact.id), storage_url=artifact.storage_url)


@router.get("/thumbnail/current")
def current_thumbnail(project_id: str, platform: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The thumbnail that will go out with this project (artifacts.chosen_thumbnail), for the Export page to show on return."""
    try:
        project = get_owned_project(db, uuid.UUID(project_id), user)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    thumb = chosen_thumbnail(db, project.id, project.platform if project.platform != "both" else platform)
    if thumb is None:
        return {"artifact_id": None, "chosen": False}
    return {"artifact_id": str(thumb.id), "chosen": not (thumb.metadata_json or {}).get("candidate"),
            "source": (thumb.metadata_json or {}).get("source")}


@router.get("/thumbnail/pick-stats")
def thumbnail_pick_stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """How often this person, choosing by hand, picked the candidate the technical ranking recommended. It is the measurement of
    whether the ranking agrees with a human eye (see services/thumbnail_rank.py), for this user only."""
    job_ids = [j.id for j in db.query(PipelineJob.id).join(Project, Project.id == PipelineJob.project_id).filter(Project.user_id == user.id).all()]
    if not job_ids:
        return thumbnail_rank.pick_stats([])
    rows = (db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.thumbnail)
            .order_by(Artifact.created_at.desc()).limit(500).all())
    picks = [bool((a.metadata_json or {}).get("recommended")) for a in rows if (a.metadata_json or {}).get("manual_pick")]
    return thumbnail_rank.pick_stats(picks)


class CaptionsResponse(BaseModel):
    artifact_id: str
    srt_text: str
    caption_style: str
    caption_position: str
    caption_font: str
    caption_font_size: int
    caption_y: float | None = None  # dragged vertical position, % from top; None = use the preset
    positions: list[str]
    fonts: list[str]


@router.get("/captions", response_model=CaptionsResponse)
def get_captions(
    project_id: str, platform: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """Feeds the caption editor — the raw SRT text plus current style/
    position, read back from the video artifact's own metadata (saved
    alongside it at assembly time) rather than re-transcribing anything."""
    try:
        project_uuid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    resolved_platform = project.platform if project.platform != "both" else platform
    artifact = _latest_video_artifact(db, project, resolved_platform)
    if artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")

    meta = artifact.metadata_json or {}
    srt_text = meta.get("captions_srt")
    if not srt_text:
        raise HTTPException(
            status_code=400,
            detail="This video was assembled before caption editing existed — re-assemble it once to enable this",
        )
    style = meta.get("caption_style") or "bold"
    return CaptionsResponse(
        artifact_id=str(artifact.id), srt_text=srt_text,
        caption_style=style,
        caption_position=meta.get("caption_position") or "bottom",
        caption_font=meta.get("caption_font") or DEFAULT_CAPTION_FONT,
        caption_font_size=meta.get("caption_font_size") or CAPTION_STYLES.get(style, CAPTION_STYLES["bold"])["font_size"],
        caption_y=meta.get("caption_y"),
        positions=list(CAPTION_POSITIONS.keys()),
        fonts=CAPTION_FONTS,
    )


class RecaptionRequest(BaseModel):
    project_id: str
    srt_text: str
    caption_style: str = "bold"
    caption_position: str = "bottom"
    caption_font: str | None = None
    caption_font_size: int | None = None
    caption_y: float | None = Field(default=None, ge=0, le=100)
    platform: str | None = None


class RecaptionResponse(BaseModel):
    task_id: str
    status: str


@router.post("/recaption", response_model=RecaptionResponse)
def recaption(data: RecaptionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Fixes a caption typo, or moves/restyles captions, by re-burning the
    edited SRT onto the existing assembled video (recaption_video) — no
    re-transcription, no re-render of scenes. The corrected video becomes
    the new latest version, same as any other artifact update."""
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if data.caption_position not in CAPTION_POSITIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported caption position: {data.caption_position}")

    resolved_platform = project.platform if project.platform != "both" else data.platform
    artifact = _latest_video_artifact(db, project, resolved_platform)
    if artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")

    async_result = recaption_video.delay(
        artifact_id=str(artifact.id), srt_text=data.srt_text,
        caption_style=data.caption_style, caption_position=data.caption_position,
        caption_font=data.caption_font, caption_font_size=data.caption_font_size,
        caption_y=data.caption_y,
    )
    return RecaptionResponse(task_id=async_result.id, status="pending")
