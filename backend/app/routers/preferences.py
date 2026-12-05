from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Preference
from app.services import persona as persona_service, regions

router = APIRouter()


class PreferenceResponse(BaseModel):
    language: str | None
    default_style: str | None
    default_voice: str | None
    default_presenter: str | None = None
    default_persona: str | None = None
    country: str | None = None

    class Config:
        from_attributes = True


class PreferenceUpdateRequest(BaseModel):
    language: str | None = None
    default_style: str | None = None
    default_voice: str | None = None
    default_presenter: str | None = None
    default_persona: str | None = None
    country: str | None = None


def _get_or_create(db: Session, user: User) -> Preference:
    pref = db.query(Preference).filter(Preference.user_id == user.id).first()
    if pref is None:
        pref = Preference(user_id=user.id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "preferences"}


@router.get("/countries")
def list_countries(tz: str | None = None):
    """Countries the trending ideas can be tuned to (code + name), the default, and a first guess from the browser's time zone
    (e.g. tz=Asia/Karachi gives PK). The guess is only a suggestion until the person saves a country."""
    return {"countries": regions.listing(), "default": regions.DEFAULT, "guess": regions.from_timezone(tz)}


@router.get("", response_model=PreferenceResponse)
def get_preferences(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_or_create(db, user)


@router.put("", response_model=PreferenceResponse)
def update_preferences(
    data: PreferenceUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pref = _get_or_create(db, user)
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "default_persona":
            value = persona_service.clean(value)
        if field == "country":
            value = regions.clean(value)          # unknown codes are dropped, never stored
        setattr(pref, field, value)
    db.commit()
    db.refresh(pref)
    return pref
