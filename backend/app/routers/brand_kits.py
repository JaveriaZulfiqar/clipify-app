"""Brand Kit CRUD — save a watermark image and intro/outro clips once,
attach to a project instead of re-uploading them every time. Follows the
same list-mine/create/delete-with-ownership-check shape already established
by templates.py, minus the "built-in" concept (every brand kit is a user's
own — there's no shared/default one)."""
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, BrandKit
from app.services import storage

router = APIRouter()

WATERMARK_POSITIONS = {"bottom-right", "bottom-left", "top-right", "top-left"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25MB — plenty for a watermark PNG or a short intro/outro clip


class BrandKitResponse(BaseModel):
    id: str
    name: str
    watermark_url: str | None
    watermark_position: str
    intro_url: str | None
    outro_url: str | None

    class Config:
        from_attributes = True


def _to_response(kit: BrandKit) -> BrandKitResponse:
    return BrandKitResponse(
        id=str(kit.id), name=kit.name, watermark_url=kit.watermark_url,
        watermark_position=kit.watermark_position, intro_url=kit.intro_url, outro_url=kit.outro_url,
    )


async def _upload_optional(file: UploadFile | None, user_id: uuid.UUID, subdir: str) -> str | None:
    if file is None or not file.filename:
        return None
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail=f"{subdir} file is too large (25MB max)")
    storage.ensure_bucket()
    key = f"brand_kit/{user_id}/{subdir}/{uuid.uuid4()}_{file.filename}"
    return storage.upload_fileobj(io.BytesIO(data), key, content_type=file.content_type)


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "brand_kits"}


@router.get("", response_model=list[BrandKitResponse])
def list_brand_kits(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    kits = db.query(BrandKit).filter(BrandKit.user_id == user.id).order_by(BrandKit.created_at.desc()).all()
    return [_to_response(k) for k in kits]


@router.post("", response_model=BrandKitResponse)
async def create_brand_kit(
    name: str = Form(...),
    watermark_position: str = Form("bottom-right"),
    watermark: UploadFile | None = File(None),
    intro: UploadFile | None = File(None),
    outro: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not name.strip():
        raise HTTPException(status_code=400, detail="Name is required")
    if watermark_position not in WATERMARK_POSITIONS:
        raise HTTPException(status_code=400, detail=f"watermark_position must be one of {sorted(WATERMARK_POSITIONS)}")

    watermark_url = await _upload_optional(watermark, user.id, "watermark")
    intro_url = await _upload_optional(intro, user.id, "intro")
    outro_url = await _upload_optional(outro, user.id, "outro")

    kit = BrandKit(
        user_id=user.id, name=name.strip(), watermark_url=watermark_url,
        watermark_position=watermark_position, intro_url=intro_url, outro_url=outro_url,
    )
    db.add(kit)
    db.commit()
    db.refresh(kit)
    return _to_response(kit)


@router.delete("/{kit_id}")
def delete_brand_kit(kit_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    kit = db.query(BrandKit).filter(BrandKit.id == kit_id).first()
    if kit is None:
        raise HTTPException(status_code=404, detail="Brand kit not found")
    if kit.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your brand kit")
    db.delete(kit)
    db.commit()
    return {"status": "deleted"}
