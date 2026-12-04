"""Thumbnail & Image Studio — works with or without a video project.

  * layered thumbnails from a topic (real photos, editable layers)
  * "magic layers": split an uploaded picture into background + subject
  * frames pulled from an uploaded video
  * AI image generation
  * saving the edited design as the project's thumbnail

Pictures live as assets under studio/<user id>/ in object storage; a design
is JSON that refers to them by id (services/thumbnail_layers.py).
"""
import asyncio
import io
import json
import logging
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from PIL import Image
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Project, User, ArtifactType
from app.services import image_gen, photo_cutout, rate_limit, storage, thumbnail_coach, thumbnail_layers, thumbnail_relevance, thumbnail_styles
from app.services.artifacts import get_or_create_job, get_owned_project, save_artifact

log = logging.getLogger("uvicorn.error")
router = APIRouter()

ASSET_RE = re.compile(r"^[0-9a-f]{16}\.(png|jpg)$")
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 300 * 1024 * 1024
ASPECTS = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1024, 1024), "4:3": (1024, 768)}


def _key(user: User, asset_id: str) -> str:
    return f"studio/{user.id}/{asset_id}"


def _store(user: User, asset_id: str, data: bytes) -> None:
    storage.ensure_bucket()
    storage.upload_fileobj(io.BytesIO(data), _key(user, asset_id), content_type="image/png" if asset_id.endswith(".png") else "image/jpeg")


def _load(user: User, asset_id: str) -> Image.Image:
    if not ASSET_RE.match(asset_id):
        raise HTTPException(status_code=400, detail="Invalid asset id")
    try:
        return Image.open(io.BytesIO(storage.download_bytes(_key(user, asset_id)))).convert("RGBA")
    except Exception:
        raise HTTPException(status_code=404, detail="Picture not found")


def _new_asset(user: User, img: Image.Image, opaque: bool = False) -> str:
    asset_id = uuid.uuid4().hex[:16] + (".jpg" if opaque else ".png")
    buf = io.BytesIO()
    (img.convert("RGB") if opaque else img.convert("RGBA")).save(buf, "JPEG" if opaque else "PNG", **({"quality": 92} if opaque else {}))
    _store(user, asset_id, buf.getvalue())
    return asset_id


def _publish_design(user: User, design: thumbnail_layers.Design) -> dict:
    for asset_id, data in design.assets.items():
        _store(user, asset_id, data)
    return design.spec()


@router.get("/asset/{asset_id}")
def get_asset(asset_id: str, user: User = Depends(get_current_user)):
    if not ASSET_RE.match(asset_id):
        raise HTTPException(status_code=400, detail="Invalid asset id")
    try:
        data = storage.download_bytes(_key(user, asset_id))
    except Exception:
        raise HTTPException(status_code=404, detail="Picture not found")
    return Response(content=data, media_type="image/png" if asset_id.endswith(".png") else "image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


class LayersRequest(BaseModel):
    style: str = "reaction"
    title: str
    script_text: str = ""
    variants: int = 2


@router.post("/thumbnail/layers")
async def thumbnail_layers_from_topic(data: LayersRequest, user: User = Depends(get_current_user)):
    """A topic in, editable layered designs out (real photos, no AI quota)."""
    if data.style not in thumbnail_styles.STYLES:
        raise HTTPException(status_code=400, detail="Unknown thumbnail style")
    if not data.title.strip():
        raise HTTPException(status_code=400, detail="Enter a title or topic")
    plan = await thumbnail_styles.plan_shot(data.title.strip(), data.script_text)
    try:
        designs = await asyncio.to_thread(thumbnail_layers.designs_for, data.style, plan, max(1, min(data.variants, 3)))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"designs": [await asyncio.to_thread(_publish_design, user, d) for d in designs], "plan": plan}


@router.post("/upload")
async def upload_image(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    raw = await file.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="That picture is over 20 MB — shrink it first")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        raise HTTPException(status_code=400, detail="That file isn't a picture we can read (use PNG, JPG or WebP)")
    if max(img.size) > 2560:
        img.thumbnail((2560, 2560))
    has_alpha = img.mode in ("RGBA", "LA") or "transparency" in img.info
    asset_id = await asyncio.to_thread(_new_asset, user, img, not has_alpha)
    return {"asset_id": asset_id, "width": img.width, "height": img.height}


@router.post("/frames")
async def frames_from_video(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    """Eight evenly spaced frames from an uploaded video, to start a thumbnail from."""
    with tempfile.TemporaryDirectory(prefix="clipify_frames_") as tmp:
        src = os.path.join(tmp, "video")
        size = 0
        with open(src, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail="That video is over 300 MB — trim it first")
                out.write(chunk)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src], capture_output=True, text=True)
        try:
            duration = float(probe.stdout.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="That file isn't a video we can read — try an MP4 or MOV")
        ids = []
        for i in range(8):
            at = duration * (i + 0.5) / 8
            out_path = os.path.join(tmp, f"f{i}.jpg")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", src, "-frames:v", "1", "-q:v", "2", out_path], capture_output=True)
            if os.path.exists(out_path):
                ids.append(await asyncio.to_thread(_new_asset, user, Image.open(out_path), True))
    if not ids:
        raise HTTPException(status_code=400, detail="Could not read any frames from that video")
    return {"frames": ids}


class AssetRequest(BaseModel):
    asset_id: str


@router.post("/split")
async def magic_layers(data: AssetRequest, user: User = Depends(get_current_user)):
    """Splits a flat picture into a background and a subject layer."""
    img = _load(user, data.asset_id)
    design = await asyncio.to_thread(thumbnail_layers.split_image, img)
    return {"design": await asyncio.to_thread(_publish_design, user, design)}


@router.post("/cutout")
async def remove_background(data: AssetRequest, user: User = Depends(get_current_user)):
    """A copy of one picture with everything but the person made transparent."""
    img = _load(user, data.asset_id)
    cut = await asyncio.to_thread(photo_cutout.cutout_person, img.convert("RGB"))
    return {"asset_id": await asyncio.to_thread(_new_asset, user, cut), "width": cut.width, "height": cut.height}


class ImageRequest(BaseModel):
    prompt: str
    aspect: str = "16:9"


@router.post("/image")
async def generate_image(data: ImageRequest, user: User = Depends(get_current_user)):
    """AI image from a description. When the free image quota is used up, falls
    back to the closest real photo from Pexels so the person isn't left empty-handed."""
    prompt = data.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Describe the picture you want")
    w, h = ASPECTS.get(data.aspect, ASPECTS["16:9"])
    with tempfile.TemporaryDirectory(prefix="clipify_img_") as tmp:
        dest = Path(tmp) / "gen.jpg"
        got = await asyncio.to_thread(image_gen.fetch_image, prompt, w, h, dest)
        if got is not None:
            img = Image.open(dest)
            asset_id = await asyncio.to_thread(_new_asset, user, img, True)
            return {"asset_id": asset_id, "width": img.width, "height": img.height, "source": "ai"}
    orient = "landscape" if w > h else "portrait" if h > w else "square"
    results = await asyncio.to_thread(photo_cutout.search_photos, prompt, orient, 6)
    for item in results:
        img = await asyncio.to_thread(photo_cutout.download_image, item["url"])
        if img is not None:
            asset_id = await asyncio.to_thread(_new_asset, user, img, True)
            return {"asset_id": asset_id, "width": img.width, "height": img.height, "source": "stock"}
    raise HTTPException(status_code=502, detail="No image service answered (the free daily AI quota may be used up) — try again later.")


def _coach_blocking(raw: bytes, design: dict | None, topic: str) -> dict:
    relevance = None
    if topic.strip():
        scores = thumbnail_relevance.relevance([raw], topic.strip())
        relevance = scores[0] if scores else None
    return thumbnail_coach.coach(raw, design, relevance)


@router.post("/coach", dependencies=[Depends(rate_limit.limit("coach", 40, 60))])
async def coach_design(png: UploadFile = File(...), design: str = Form("{}"), topic: str = Form(""), user: User = Depends(get_current_user)):
    """Plain-language feedback on the design as it is right now (see services/thumbnail_coach.py). Nothing is stored."""
    raw = await png.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="That image is too large")
    try:
        spec = json.loads(design) if design else {}
        Image.open(io.BytesIO(raw)).verify()
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the image")
    return await asyncio.to_thread(_coach_blocking, raw, spec if isinstance(spec, dict) else None, topic[:300])


@router.post("/save")
async def save_design(
    png: UploadFile = File(...), design: str = Form("{}"), title: str = Form("Thumbnail"),
    project_id: str = Form(""), db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """Stores the finished picture as a thumbnail version. With no project, a
    standalone one is created so it still shows in History."""
    raw = await png.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="That image is too large")
    try:
        Image.open(io.BytesIO(raw)).verify()
        layers = json.loads(design)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the finished image")
    if project_id:
        try:
            project = get_owned_project(db, uuid.UUID(project_id), user)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid project_id")
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
    else:
        project = Project(user_id=user.id, title=(title.strip() or "Thumbnail")[:120], platform="youtube")
        db.add(project)
        db.flush()
    job = get_or_create_job(db, project)
    storage.ensure_bucket()
    key = f"thumbnail/{user.id}/{job.id}/{uuid.uuid4()}.png"
    url = storage.upload_fileobj(io.BytesIO(raw), key, content_type="image/png")
    # the same checks the coach showed, recomputed here (never trusted from the browser) so the publish record carries real numbers
    scores: dict = {}
    try:
        report = await asyncio.to_thread(_coach_blocking, raw, layers if isinstance(layers, dict) else None, title)
        scores = {"technical": report["technical"], "relevance": report["relevance"], "score": report["score"], "coach_label": report["label"]}
    except Exception as e:  # noqa: BLE001 (feedback is a bonus; saving never fails because of it)
        log.warning("coach on save failed: %s", str(e)[:160])
    artifact = save_artifact(
        db, job, "thumbnail", ArtifactType.thumbnail, url,
        metadata={"source": "studio", "candidate": False, "prompt": title, "design": layers, "version_note": "Edited in Thumbnail Studio", **scores},
        platform=None,
    )
    db.commit()
    return {"artifact_id": str(artifact.id), "project_id": str(project.id)}
