import uuid

import os
import subprocess
import tempfile

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.services import rate_limit
from app.models import User, Artifact, ArtifactType
from app.services.artifacts import get_owned_project, get_or_create_job, get_owned_job, get_latest_video_artifact
from app.services import clip_checks, presenter, sfx, storage
from fastapi.responses import FileResponse
from app.tasks import assemble_video, regenerate_scene

router = APIRouter()


class VideoAssembleRequest(BaseModel):
    project_id: str
    style: str | None = None  # falls back to the project's latest script style
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    zoom: bool = True
    # "bold" (default) = big word-by-word pop-in captions; "classic" = the
    # smaller sentence-fragment cues the pipeline originally shipped with.
    caption_style: str = "bold"
    # "bottom" (default), "middle", or "top" — see CAPTION_POSITIONS.
    caption_position: str = "bottom"
    # None means "use caption_style's own default" for both — see
    # CAPTION_FONTS / CAPTION_STYLES.
    caption_font: str | None = None
    caption_font_size: int | None = None
    # Required when the project targets "both" platforms — picks which
    # platform's voiceover/aspect framing this assembly uses. Ignored (falls
    # back to project.platform) for a single-platform project.
    platform: str | None = None
    # Best-effort AI-generated scene backgrounds instead of Pexels stock
    # (ai_video.py) — free, but community-hosted with no SLA, so this is a
    # per-scene attempt with automatic fallback to stock/color, never a hard
    # requirement. Silently has no effect if HF_TOKEN isn't configured.
    ai_video_scenes: bool = False
    # Independent of the voiceover's own language — e.g. a Korean voice with
    # English captions. Omit or set equal to the voice's language for
    # today's default (captions in the same language as the voice, unchanged).
    subtitle_language: str | None = None
    # None (default) = today's stock/AI-video scenes, unchanged. "avatar" or
    # "photoreal" replaces every scene's footage with a single shared AI
    # presenter lip-synced to the real voiceover (presenter.py) — free,
    # best-effort, silently has no effect without an HF_TOKEN configured.
    presenter_style: str | None = None
    presenter_fast: bool = False  # faster, lower-quality Photoreal lip-sync
    # Cartoon presenter only: a key of presenter.CHARACTERS keeps the same look in every video; None = a random look each time.
    presenter_character: str | None = None
    # "none" (default, hard cuts, free) or "crossfade" (0.2 s dissolves between scenes; one extra encode pass, see services/transitions.py)
    transition: str = "none"
    # A short synthesised sound on every scene cut ("none" or a key from GET /video/sfx), and how loud it is (0-100).
    sfx: str = "none"
    sfx_volume: int = 50


class VideoAssembleResponse(BaseModel):
    job_id: str
    task_id: str
    status: str


class VideoStatusResponse(BaseModel):
    job_id: str
    status: str
    current_stage: str


class SceneItem(BaseModel):
    index: int
    start: float
    end: float
    text: str


class ScenesResponse(BaseModel):
    artifact_id: str
    scenes: list[SceneItem]
    # The render's own checks (footage sources, caption fixes, length gap) —
    # shown as a small summary under the video.
    quality: dict | None = None


class RegenerateSceneRequest(BaseModel):
    project_id: str
    platform: str | None = None
    # Regenerate this persisted scene (from GET /video/scenes) — OR supply
    # start/end directly for an arbitrary time range that doesn't line up
    # with any scene boundary. Exactly one of these two modes applies.
    scene_index: int | None = None
    start: float | None = None
    end: float | None = None
    # Overrides what gets searched/generated for the replacement footage.
    # Optional (falls back to the scene's own stored text) when scene_index
    # is given; required for a custom start/end range, since there's no
    # stored text to fall back to.
    prompt: str | None = None
    # None = use whatever this video was originally assembled with.
    ai_video_scenes: bool | None = None


class RegenerateSceneResponse(BaseModel):
    task_id: str
    status: str


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "video"}


@router.get("/presenter-characters")
def list_presenter_characters(user: User = Depends(get_current_user)):
    """The cartoon presenter's character pack (name and main colours, for drawing a swatch in the picker)."""
    return [{"key": k, "label": v["label"], "skin": "#%02x%02x%02x" % v["skin"], "hair": "#%02x%02x%02x" % v["hair"],
             "shirt": "#%02x%02x%02x" % v["shirt"]} for k, v in presenter.CHARACTERS.items()]


@router.get("/sfx")
def list_sfx(user: User = Depends(get_current_user)):
    """Sound effects whose file is present on the server."""
    return sfx.available()


@router.get("/sfx-preview/{key}")
def sfx_preview(key: str, user: User = Depends(get_current_user)):
    if key not in sfx.SFX_KEYS or not (sfx.SFX_DIR / f"{key}.wav").exists():
        raise HTTPException(status_code=404, detail="Unknown sound effect")
    return FileResponse(sfx.SFX_DIR / f"{key}.wav", media_type="audio/wav")


@router.post("/assemble", response_model=VideoAssembleResponse, dependencies=[Depends(rate_limit.limit("render", 20, 3600))])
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

    # A "both" project has no single project.platform to assemble for — the
    # caller (the pipeline's platform toggle) must say which one. A
    # single-platform project ignores whatever's sent here and always uses
    # its own platform, so old clients that never send this keep working.
    platform = project.platform if project.platform != "both" else data.platform
    if not platform or platform not in ("youtube", "facebook"):
        raise HTTPException(status_code=400, detail="This project targets both platforms — specify which one to assemble")

    voice_artifact = (
        db.query(Artifact)
        .filter(
            Artifact.job_id == job.id,
            Artifact.type == ArtifactType.voice,
            (Artifact.platform == platform) | (Artifact.platform.is_(None)),
        )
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
            .filter(
                Artifact.job_id == job.id,
                Artifact.type == ArtifactType.script,
                (Artifact.platform == platform) | (Artifact.platform.is_(None)),
            )
            .order_by(Artifact.version_number.desc())
            .first()
        )
        style = (script_artifact.metadata_json or {}).get("style", "storytelling") if script_artifact else "storytelling"

    async_result = assemble_video.delay(
        job_id=str(job.id),
        style=style,
        platform=platform,
        brightness=data.brightness,
        contrast=data.contrast,
        saturation=data.saturation,
        zoom=data.zoom,
        caption_style=data.caption_style,
        caption_position=data.caption_position,
        caption_font=data.caption_font,
        caption_font_size=data.caption_font_size,
        ai_video_scenes=data.ai_video_scenes,
        subtitle_language=data.subtitle_language,
        presenter_style=data.presenter_style,
        presenter_fast=data.presenter_fast,
        presenter_character=data.presenter_character if data.presenter_character in presenter.CHARACTERS else None,
        transition=data.transition if data.transition in ("none", "crossfade") else "none",
        sfx=data.sfx if data.sfx in sfx.SFX_KEYS else "none",
        sfx_volume=max(0, min(100, data.sfx_volume)),
    )

    return VideoAssembleResponse(job_id=str(job.id), task_id=async_result.id, status="queued")


@router.get("/{job_id}/status", response_model=VideoStatusResponse)
def get_status(job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = get_owned_job(db, job_id, user)
    return VideoStatusResponse(job_id=str(job.id), status=job.status.value, current_stage=job.current_stage.value)


@router.get("/scenes", response_model=ScenesResponse)
def get_scenes(
    project_id: str, platform: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """Feeds the scene-by-scene editor on the Video Assembly page — the
    real time range and source text for each scene, read back from the
    video artifact's own metadata (saved at assembly time, see
    tasks.py::assemble_video) rather than re-transcribing anything."""
    try:
        project_uuid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    resolved_platform = project.platform if project.platform != "both" else platform
    artifact = get_latest_video_artifact(db, project, resolved_platform)
    if artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")

    meta = artifact.metadata_json or {}
    scenes = meta.get("scenes") or []
    return ScenesResponse(
        artifact_id=str(artifact.id),
        scenes=[SceneItem(**{k: s[k] for k in ("index", "start", "end", "text")}) for s in scenes],
        quality=meta.get("quality"),
    )


@router.post("/regenerate-scene", response_model=RegenerateSceneResponse)
def regenerate_scene_endpoint(
    data: RegenerateSceneRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """Redoes one scene's footage — or an arbitrary time range's — without
    re-transcribing the voiceover or re-planning cuts (regenerate_scene,
    tasks.py). Everything outside the requested range, and the captions/
    voiceover themselves, come out unchanged."""
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    resolved_platform = project.platform if project.platform != "both" else data.platform
    artifact = get_latest_video_artifact(db, project, resolved_platform)
    if artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")

    meta = artifact.metadata_json or {}
    scenes = meta.get("scenes") or []

    if data.scene_index is not None:
        if not (0 <= data.scene_index < len(scenes)):
            raise HTTPException(status_code=400, detail="Invalid scene_index")
        scene = scenes[data.scene_index]
        start, end = float(scene["start"]), float(scene["end"])
        prompt = (data.prompt or "").strip() or scene["text"]
    else:
        if data.start is None or data.end is None or not (data.prompt or "").strip():
            raise HTTPException(status_code=400, detail="A custom time range needs start, end, and a prompt")
        if data.end <= data.start:
            raise HTTPException(status_code=400, detail="end must be after start")
        start, end = data.start, data.end
        prompt = data.prompt.strip()

    ai_enabled = data.ai_video_scenes if data.ai_video_scenes is not None else meta.get("ai_video_scenes", False)

    async_result = regenerate_scene.delay(
        artifact_id=str(artifact.id), start=start, end=end, prompt=prompt,
        ai_video_enabled=ai_enabled, scene_index=data.scene_index,
    )
    return RegenerateSceneResponse(task_id=async_result.id, status="pending")


class ProblemItem(BaseModel):
    start: float
    end: float
    reason: str
    scene_index: int | None = None
    prompt: str = ""  # the scene's own text, as a ready-made description for the fix


class ProblemsResponse(BaseModel):
    problems: list[ProblemItem]


def _owned_video_artifact(db: Session, user: User, project_id: str, platform: str | None) -> Artifact:
    try:
        project_uuid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")
    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    artifact = get_latest_video_artifact(db, project, project.platform if project.platform != "both" else platform)
    if artifact is None:
        raise HTTPException(status_code=400, detail="This project has no assembled video yet")
    return artifact


@router.get("/problems", response_model=ProblemsResponse)
def find_problem_sections(
    project_id: str, platform: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """Scans the assembled video for sections worth replacing (black, blank/
    no-footage, frozen, blurry — see clip_checks.find_bad_sections) and
    returns them as ready-to-fix ranges."""
    artifact = _owned_video_artifact(db, user, project_id, platform)
    scenes = (artifact.metadata_json or {}).get("scenes") or []
    key = storage.key_from_storage_url(artifact.storage_url)
    graded_key = key[: -len("final.mp4")] + "graded.mp4" if key.endswith("final.mp4") else key
    with tempfile.TemporaryDirectory(prefix="clipify_scan_") as tmp:
        local = os.path.join(tmp, "scan.mp4")
        try:
            storage.download_to_path(graded_key, local)  # pre-caption sibling, so burned-in text can't skew the scan
        except Exception:
            storage.download_to_path(key, local)
        found = clip_checks.find_bad_sections(local, scenes)
    by_index = {s.get("index"): s.get("text", "") for s in scenes}
    return ProblemsResponse(problems=[ProblemItem(**p, prompt=by_index.get(p.get("scene_index"), "")) for p in found])


MAX_REPLACEMENT_BYTES = 150 * 1024 * 1024


@router.post("/replace-range", response_model=RegenerateSceneResponse)
async def replace_range_with_upload(
    project_id: str = Form(...), start: float = Form(...), end: float = Form(...),
    platform: str | None = Form(None), file: UploadFile = File(...),
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """Replaces [start, end) with the user's own footage. Same splice as
    regenerate-scene (so the voiceover, captions and everything outside the
    range stay identical, and the same consistency checks run) — the only
    difference is the new clip comes from the upload instead of a model."""
    if end <= start:
        raise HTTPException(status_code=400, detail="end must be after start")
    artifact = _owned_video_artifact(db, user, project_id, platform)

    with tempfile.TemporaryDirectory(prefix="clipify_upload_") as tmp:
        local = os.path.join(tmp, "upload")
        size = 0
        with open(local, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_REPLACEMENT_BYTES:
                    raise HTTPException(status_code=413, detail="That clip is over 150 MB — trim or compress it first")
                out.write(chunk)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type:format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", local],
            capture_output=True, text=True,
        )
        if probe.returncode != 0 or "video" not in probe.stdout:
            raise HTTPException(status_code=400, detail="That file isn't a video we can read — try an MP4 or MOV")
        storage.ensure_bucket()
        key = f"replacement/{user.id}/{uuid.uuid4()}"
        with open(local, "rb") as f:
            storage.upload_fileobj(f, key, content_type=file.content_type or "video/mp4")

    async_result = regenerate_scene.delay(
        artifact_id=str(artifact.id), start=start, end=end, prompt="(your uploaded clip)", replacement_key=key,
    )
    return RegenerateSceneResponse(task_id=async_result.id, status="pending")
