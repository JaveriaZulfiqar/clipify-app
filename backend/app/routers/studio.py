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
import base64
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
from app.models import Artifact, ArtifactType, PipelineJob, Project, User
from app.services import image_gen, image_prompt, magic_edit, photo_cutout, rate_limit, storage, thumbnail_coach, thumbnail_layers, thumbnail_relevance, thumbnail_styles
from app.services.artifacts import get_or_create_job, get_owned_project, save_artifact, thumbnail_history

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
    style: str = "story"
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
    plan = await thumbnail_styles.plan_shot(data.title.strip(), data.script_text, request=data.title.strip())
    variants = max(1, min(data.variants, 3))
    note = ""
    try:
        if data.style in ("story", "scene"):
            designs, source = await asyncio.to_thread(thumbnail_layers.story_designs, plan, variants)
            if source == "stock":
                note = ("The free AI picture allowance is used up right now, so these use real stock photos of your topic instead. "
                        "Try \u201cRealistic scene\u201d again later for a picture drawn for your topic.")
        else:
            try:
                designs = await asyncio.to_thread(thumbnail_layers.designs_for, data.style, plan, variants)
            except RuntimeError:
                # No stock person fits this topic: a realistic topic picture instead of a random stranger.
                designs, _ = await asyncio.to_thread(thumbnail_layers.story_designs, plan, variants)
                note = "No stock photo of a fitting person was found for this topic, so these show the topic itself."
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"designs": [await asyncio.to_thread(_publish_design, user, d) for d in designs], "plan": plan, "note": note}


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


# ---------------------------------------------------------------- Magic Editor (services/magic_edit.py)

_magic_gate = asyncio.Semaphore(1)     # one heavy model run at a time, so editing never starves video rendering on the 2-CPU server
MAX_MASK_BYTES = 6 * 1024 * 1024


class MaskRequest(BaseModel):
    asset_id: str
    mask: str                           # PNG as a data URL or plain base64; white (or opaque) = the area to work on


class LiftRequest(MaskRequest):
    fill: bool = True                   # fill the hole it leaves behind


class ClickPoint(BaseModel):
    x: float                            # 0..1 across the picture
    y: float                            # 0..1 down the picture
    label: int = 1                      # 1 = part of the thing, 0 = not part of it


class SelectRequest(BaseModel):
    asset_id: str
    points: list[ClickPoint]


def _decode_mask(data: str) -> Image.Image:
    raw = data.split(",", 1)[1] if data.startswith("data:") else data
    try:
        blob = base64.b64decode(raw, validate=False)
        if len(blob) > MAX_MASK_BYTES:
            raise ValueError("too large")
        m = Image.open(io.BytesIO(blob))
        m.load()
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the painted area")
    return m.getchannel("A") if m.mode in ("RGBA", "LA") else m.convert("L")      # a browser canvas keeps the painted area in its alpha channel


def _mask_data_url(mask: Image.Image) -> str:
    out = Image.new("RGBA", mask.size, (255, 255, 255, 0))
    out.putalpha(mask.convert("L"))
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _magic_guard(fn, *args):
    try:
        return fn(*args)
    except magic_edit.MagicEditUnavailable as e:
        raise HTTPException(status_code=503, detail=f"{e} Magic Editor is unavailable right now.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _erase_blocking(img: Image.Image, mask: Image.Image) -> Image.Image:
    if magic_edit.has_transparency(img):
        return magic_edit.erase_transparent(img, mask)       # a cut-out layer: erasing = making it see-through
    return magic_edit.inpaint(img, mask)


@router.get("/magic/status")
def magic_status(user: User = Depends(get_current_user)):
    return {"available": magic_edit.available()}


@router.post("/magic/select", dependencies=[Depends(rate_limit.limit("magic_select", 150, 600))])
async def magic_select(data: SelectRequest, user: User = Depends(get_current_user)):
    """Clicks in, a mask of the clicked thing out (MobileSAM). Nothing is stored."""
    img = _load(user, data.asset_id)
    pts = [(min(max(p.x, 0.0), 1.0) * (img.width - 1), min(max(p.y, 0.0), 1.0) * (img.height - 1), 1 if p.label else 0) for p in data.points[: magic_edit.MAX_POINTS]]
    async with _magic_gate:
        mask = await asyncio.to_thread(_magic_guard, magic_edit.select, img, pts, f"{user.id}:{data.asset_id}")
    area = sum(1 for v in mask.resize((64, 64)).getdata() if v) / 4096
    return {"mask": _mask_data_url(mask), "coverage": round(area, 4)}


@router.post("/magic/erase", dependencies=[Depends(rate_limit.limit("magic_fill", 40, 600))])
async def magic_erase(data: MaskRequest, user: User = Depends(get_current_user)):
    """Fills the painted/selected area with matching background (LaMa) and returns the edited picture as a new asset."""
    img = _load(user, data.asset_id)
    mask = _decode_mask(data.mask)
    if mask.resize(img.size).point(lambda v: 255 if v > 127 else 0).getbbox() is None:
        raise HTTPException(status_code=400, detail="Paint or select something first")
    async with _magic_gate:
        out = await asyncio.to_thread(_magic_guard, _erase_blocking, img, mask)
    return {"asset_id": await asyncio.to_thread(_new_asset, user, out), "width": out.width, "height": out.height}


@router.post("/magic/lift", dependencies=[Depends(rate_limit.limit("magic_fill", 40, 600))])
async def magic_lift(data: LiftRequest, user: User = Depends(get_current_user)):
    """Cuts the selected thing out as its own transparent picture (and, with fill, returns the original with the gap filled in)."""
    img = _load(user, data.asset_id)
    mask = _decode_mask(data.mask)
    async with _magic_gate:
        res = await asyncio.to_thread(_magic_guard, magic_edit.lift, img, mask, data.fill)
    layer = res["layer"]
    out = {
        "layer": {"asset_id": await asyncio.to_thread(_new_asset, user, layer), "width": layer.width, "height": layer.height},
        "box": {"x": res["box"][0], "y": res["box"][1], "w": res["box"][2], "h": res["box"][3]},
        "natural": {"w": img.width, "h": img.height},
        "background": None,
    }
    if res["background"] is not None:
        bg = res["background"]
        out["background"] = {"asset_id": await asyncio.to_thread(_new_asset, user, bg), "width": bg.width, "height": bg.height}
    return out


@router.post("/magic/cutout-object", dependencies=[Depends(rate_limit.limit("magic_fill", 40, 600))])
async def magic_cutout_object(data: AssetRequest, user: User = Depends(get_current_user)):
    """Background remover for any picture (not only people): keeps the main object in the middle, same size and place."""
    img = _load(user, data.asset_id)
    async with _magic_gate:
        res = await asyncio.to_thread(_magic_guard, magic_edit.cutout_main_object, img, False)
    return {"asset_id": await asyncio.to_thread(_new_asset, user, res["layer"])}


class ObjectRequest(BaseModel):
    prompt: str


def _stock_for(prompt: str, orientation: str, count: int) -> list[Image.Image]:
    """Stock photos that really show what was typed (their description names it), best match first; [] rather than a wrong
    picture. A search for "simple jerrycan" once came back as a photo of an army tank."""
    items = photo_cutout.search_photos(image_prompt.search_query(prompt), orientation, 15)
    out: list[Image.Image] = []
    for item in image_prompt.matching_stock(items, prompt)[: count + 2]:
        img = photo_cutout.download_image(item["url"])
        if img is not None:
            out.append(img)
        if len(out) >= count:
            break
    return out


@router.post("/magic/object", dependencies=[Depends(rate_limit.limit("magic_object", 20, 3600))])
async def magic_add_object(data: ObjectRequest, user: User = Depends(get_current_user)):
    """A described object as a ready cut-out layer: the image model draws it on a plain background, then MobileSAM cuts it out.
    When the free image quota is used up, the closest stock photo is cut out instead and `source` says so."""
    prompt = data.prompt.strip()[:200]
    if not prompt:
        raise HTTPException(status_code=400, detail="Describe the object you want to add")
    candidates: list[tuple[Image.Image, str]] = []
    with tempfile.TemporaryDirectory(prefix="clipify_obj_") as tmp:
        dest = Path(tmp) / "obj.jpg"
        plan = await image_prompt.plan_picture(prompt)
        if await asyncio.to_thread(image_prompt.make_picture, prompt, plan, 768, 768, dest, True) is not None:
            candidates.append((Image.open(dest).convert("RGB"), "ai"))
    if not candidates:
        candidates = [(img, "stock") for img in await asyncio.to_thread(_stock_for, prompt, "square", 3)]
    if not candidates:
        raise HTTPException(status_code=502, detail=f"The free AI image quota is used up and no real photo of “{prompt}” was found. "
                                                    "Try again later, or upload a picture of it.")
    last_error = "Could not cut the object out cleanly."
    for img, source in candidates:
        try:
            async with _magic_gate:
                res = await asyncio.to_thread(_magic_guard, magic_edit.cutout_main_object, img, True)
        except HTTPException as e:
            if e.status_code == 503:
                raise
            last_error = str(e.detail)
            continue
        layer = res["layer"]
        return {"asset_id": await asyncio.to_thread(_new_asset, user, layer), "width": layer.width, "height": layer.height, "source": source}
    raise HTTPException(status_code=422, detail=last_error)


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
        plan = await image_prompt.plan_picture(prompt)
        got = await asyncio.to_thread(image_prompt.make_picture, prompt, plan, w, h, dest)
        if got is not None:
            img = Image.open(dest)
            asset_id = await asyncio.to_thread(_new_asset, user, img, True)
            # "fits" False = after one retry the checker still did not see the requested thing: the page says so instead of
            # presenting a wrong picture as the answer.
            return {"asset_id": asset_id, "width": img.width, "height": img.height, "source": "ai",
                    "checked": got["checked"], "fits": got["fits"], "main": plan.get("main") or prompt}
    orient = "landscape" if w > h else "portrait" if h > w else "square"
    for img in await asyncio.to_thread(_stock_for, prompt, orient, 1):
        asset_id = await asyncio.to_thread(_new_asset, user, img, True)
        return {"asset_id": asset_id, "width": img.width, "height": img.height, "source": "stock"}
    raise HTTPException(status_code=502, detail=f"The free AI image quota is used up and no real photo of “{prompt}” was found. "
                                                "Try again later, or upload a picture of it.")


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


@router.get("/thumbnails")
def my_thumbnails(limit: int = 60, chosen_only: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Thumbnail history across all of the person's projects, newest first: every picture made on the Export page or saved from
    the Studio, with the project it belongs to and whether it is the one that goes out."""
    items: list[dict] = []
    for project in db.query(Project).filter(Project.user_id == user.id).all():
        for t in thumbnail_history(db, project):
            if chosen_only and not t["chosen"]:
                continue
            items.append({**t, "project_id": str(project.id), "project_title": project.title})
    items.sort(key=lambda t: t["created_at"] or "", reverse=True)
    return {"thumbnails": items[: max(1, min(limit, 200))], "total": len(items)}


class OpenThumbnailRequest(BaseModel):
    project_id: str
    artifact_id: str


@router.post("/open-thumbnail")
async def open_thumbnail(data: OpenThumbnailRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """A saved thumbnail back in the editor. One saved from the Studio comes back with all its layers when its pictures are still
    stored; any other (or one whose pictures are gone) opens as a single picture layer to edit on top of."""
    try:
        project = get_owned_project(db, uuid.UUID(data.project_id), user)
        artifact_uuid = uuid.UUID(data.artifact_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid id")
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    art = db.query(Artifact).filter(Artifact.id == artifact_uuid, Artifact.job_id.in_(job_ids),
                                    Artifact.type == ArtifactType.thumbnail).first() if job_ids else None
    if art is None:
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    base = {"project_id": str(project.id), "project_title": project.title}
    design = (art.metadata_json or {}).get("design")
    if isinstance(design, dict) and isinstance(design.get("layers"), list) and design.get("width") and design.get("height"):
        assets = [l.get("assetId") for l in design["layers"] if isinstance(l, dict) and l.get("assetId")]
        if all(ASSET_RE.match(a or "") and storage.object_exists(_key(user, a)) for a in assets):
            return {**base, "design": design, "layered": True}
    try:
        img = Image.open(io.BytesIO(storage.download_bytes(storage.key_from_storage_url(art.storage_url)))).convert("RGB")
    except Exception:
        raise HTTPException(status_code=404, detail="That thumbnail's picture is no longer stored")
    k = min(1.0, 1280 / max(img.width, img.height))
    w, h = max(1, round(img.width * k)), max(1, round(img.height * k))
    asset_id = await asyncio.to_thread(_new_asset, user, img.resize((w, h)) if k < 1 else img, True)
    layer = {"id": uuid.uuid4().hex[:10], "type": "image", "name": "Saved thumbnail", "x": 0, "y": 0, "width": w, "height": h,
             "rotation": 0, "opacity": 1, "visible": True, "locked": False, "assetId": asset_id}
    return {**base, "design": {"width": w, "height": h, "layers": [layer]}, "layered": False}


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
