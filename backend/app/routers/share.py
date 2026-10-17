"""Read-only share links (requirements Module 9, "share project links with collaborators").

POST   /share/project/{project_id}   (owner)  create a link; the token is returned ONCE, only its hash is stored; replaces any earlier link
DELETE /share/project/{project_id}   (owner)  revoke
GET    /share/view/{token}           (public) title, platform, script, hooks, whether a video exists
GET    /share/view/{token}/video     (public) the latest assembled video
A link shows exactly what the owner shared (script, hooks, video), never the account, email or tokens, and cannot change anything. It expires
after 14 days. Public routes are rate-limited per IP and answer 404 for unknown, revoked or expired links alike.
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Artifact, ArtifactType, PipelineJob, Project, ProjectShare, User
from app.services import rate_limit, storage
from app.services.artifacts import get_latest_video_artifact, get_owned_project

router = APIRouter()
TTL_DAYS = 14


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _guard(request: Request) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    allowed, retry = rate_limit.hit(f"share:{ip}", 60, 60)
    if not allowed:
        raise HTTPException(status_code=429, detail="Too many requests", headers={"Retry-After": str(int(retry) + 1)})


def _resolve(db: Session, token: str) -> Project:
    share = db.query(ProjectShare).filter(ProjectShare.token_hash == _hash(token)).first()
    now = datetime.now(timezone.utc)
    if share is None or share.revoked or (share.expires_at and share.expires_at < now):
        raise HTTPException(status_code=404, detail="This link is not valid any more")
    project = db.query(Project).filter(Project.id == share.project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail="This link is not valid any more")
    return project


@router.post("/project/{project_id}")
def create_share(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    db.query(ProjectShare).filter(ProjectShare.project_id == project.id, ProjectShare.revoked.is_(False)).update({"revoked": True})
    token = secrets.token_urlsafe(24)
    db.add(ProjectShare(project_id=project.id, token_hash=_hash(token), created_by=user.id, expires_at=datetime.now(timezone.utc) + timedelta(days=TTL_DAYS)))
    db.commit()
    return {"token": token, "path": f"/share/{token}", "expires_in_days": TTL_DAYS}


@router.delete("/project/{project_id}")
def revoke_share(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    n = db.query(ProjectShare).filter(ProjectShare.project_id == project.id, ProjectShare.revoked.is_(False)).update({"revoked": True})
    db.commit()
    return {"revoked": n}


@router.get("/view/{token}")
def view_share(token: str, request: Request, db: Session = Depends(get_db)):
    _guard(request)
    project = _resolve(db, token)
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    script = (db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.script).order_by(Artifact.created_at.desc()).first()) if job_ids else None
    text, hooks = "", []
    if script is not None:
        try:
            text = storage.download_bytes(storage.key_from_storage_url(script.storage_url)).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            text = ""
        hooks = (script.metadata_json or {}).get("hooks", [])
    video = get_latest_video_artifact(db, project, None) if job_ids else None
    return {"title": project.title, "platform": project.platform, "script": text, "hooks": hooks, "has_video": video is not None}


@router.get("/view/{token}/video")
def view_share_video(token: str, request: Request, db: Session = Depends(get_db)):
    _guard(request)
    project = _resolve(db, token)
    video = get_latest_video_artifact(db, project, None)
    if video is None:
        raise HTTPException(status_code=404, detail="No video has been made for this project yet")
    data = storage.download_bytes(storage.key_from_storage_url(video.storage_url))
    return Response(content=data, media_type="video/mp4", headers={"Cache-Control": "private, max-age=300"})
