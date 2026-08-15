"""Module 11 — Templates. Parameter presets (script style/tone/duration,
voice settings, visual defaults) a user applies in one click instead of
configuring every field by hand across Script/Voice/Video Assembly. Not a
media asset library: Video Assembly already sources real per-scene visuals
from Pexels and background music from voice.py's existing 4 styles, so
there's nothing for a template to point at beyond parameter values — see
app/models/template.py's docstring.
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Template

router = APIRouter()


class TemplateResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    platform: str
    style: str
    tone: str
    duration: str
    voice_gender: str
    voice_pitch: str
    voice_speed: str
    bg_music: bool
    music_style: str | None
    brightness: float
    contrast: float
    saturation: float
    zoom: bool
    is_builtin: bool
    created_at: datetime

    class Config:
        from_attributes = True


class TemplateCreateRequest(BaseModel):
    name: str
    description: str = ""
    platform: str = "youtube"
    style: str = "storytelling"
    tone: str = "casual"
    duration: str = "60"
    voice_gender: str = "female"
    voice_pitch: str = "normal"
    voice_speed: str = "1"
    bg_music: bool = False
    music_style: str | None = None
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    zoom: bool = True


def _to_response(t: Template) -> TemplateResponse:
    return TemplateResponse(
        id=t.id, name=t.name, description=t.description,
        platform=t.platform, style=t.style, tone=t.tone, duration=t.duration,
        voice_gender=t.voice_gender, voice_pitch=t.voice_pitch, voice_speed=t.voice_speed,
        bg_music=t.bg_music, music_style=t.music_style,
        brightness=t.brightness, contrast=t.contrast, saturation=t.saturation, zoom=t.zoom,
        is_builtin=t.user_id is None,
        created_at=t.created_at,
    )


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "templates"}


@router.get("", response_model=list[TemplateResponse])
def list_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    templates = (
        db.query(Template)
        .filter(or_(Template.user_id.is_(None), Template.user_id == user.id))
        .order_by(Template.user_id.is_(None).desc(), Template.created_at)
        .all()
    )
    return [_to_response(t) for t in templates]


@router.post("", response_model=TemplateResponse)
def create_template(
    data: TemplateCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not data.name.strip():
        raise HTTPException(status_code=400, detail="Name cannot be empty")
    template = Template(user_id=user.id, **data.model_dump())
    template.name = data.name.strip()
    db.add(template)
    db.commit()
    db.refresh(template)
    return _to_response(template)


@router.delete("/{template_id}")
def delete_template(template_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    template = db.query(Template).filter(Template.id == template_id).first()
    if template is None:
        raise HTTPException(status_code=404, detail="Template not found")
    if template.user_id is None:
        raise HTTPException(status_code=403, detail="Built-in templates can't be deleted")
    if template.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your template")
    db.delete(template)
    db.commit()
    return {"status": "deleted"}
