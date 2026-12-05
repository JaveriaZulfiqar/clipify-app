import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Artifact, ArtifactType, Account, PublishJob, PublishStatus, PipelineJob
from app.services.artifacts import chosen_thumbnail, get_owned_project
import asyncio

from app.services import storage, compliance
from app.models import Project
from datetime import timedelta
from app.services.token_refresh import get_valid_google_access_token
from app.services.youtube_publish import set_thumbnail, explain_thumbnail_error
from app.services.video_history import history_for_user
from app.services.publish_features import build_features
from app.tasks import publish_video

router = APIRouter()


class PublishRequest(BaseModel):
    project_id: str
    account_ids: list[str]
    title: str
    description: str = ""
    watermark: bool = False
    privacy: str = "unlisted"        # YouTube only: "public", "unlisted" or "private"
    # ISO 8601 datetime, e.g. "2026-08-20T14:30:00" — omit or leave null to
    # publish immediately instead of scheduling for later.
    scheduled_at: str | None = None


class PublishJobRef(BaseModel):
    publish_job_id: str
    account_id: str
    platform: str
    status: str


class PublishStatusResponse(BaseModel):
    publish_job_id: str
    status: str
    platform: str
    external_url: str | None
    error_message: str | None
    scheduled_at: str | None
    title: str | None = None
    published_at: str | None = None


def _owned_publish_job(db: Session, job_id: uuid.UUID, user: User) -> PublishJob:
    job = db.query(PublishJob).filter(PublishJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Publish job not found")
    project = get_owned_project(db, job.project_id, user)
    if project is None:
        raise HTTPException(status_code=403, detail="Not your project")
    return job


def _latest_script_text(db: Session, job_ids: list) -> str:
    row = db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.script).order_by(Artifact.created_at.desc()).first() if job_ids else None
    if row is None:
        return ""
    try:
        return storage.download_bytes(storage.key_from_storage_url(row.storage_url)).decode("utf-8", errors="ignore")
    except Exception:  # noqa: BLE001 — the snapshot is a bonus; never block a publish on it
        return ""


def _snapshot_features(db: Session, job_ids: list, video: Artifact, platform: str, title: str, script_text: str, scheduled_dt) -> dict | None:
    """Saves what is known about the video now, for the model that learns from this app's own uploads. Never raises."""
    try:
        scenes = (video.metadata_json or {}).get("scenes") or []
        duration = float(scenes[-1]["end"]) if scenes else None
        thumbs = (
            db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.thumbnail,
                                      (Artifact.platform == platform) | (Artifact.platform.is_(None)))
            .order_by(Artifact.created_at.desc()).limit(20).all()
        ) if job_ids else []
        # The one the person chose (candidate=False after /thumbnail/select), not merely the newest candidate offered.
        thumb = next((t for t in thumbs if not (t.metadata_json or {}).get("candidate")), None)
        return build_features(title, duration, (thumb.metadata_json or {}) if thumb else None, script_text, scheduled_dt or datetime.now(timezone.utc))
    except Exception:  # noqa: BLE001
        return None


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "publish"}


@router.get("/history")
def publish_history(limit: int = 50, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Every video this person has published or scheduled, across all projects, newest first: when it went out, its title,
    its topic and its latest numbers. Shown before a new video is made."""
    return history_for_user(db, user, limit)


@router.post("", response_model=list[PublishJobRef])
def start_publish(data: PublishRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        project_uuid = uuid.UUID(data.project_id)
        account_uuids = [uuid.UUID(a) for a in data.account_ids]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id or account_id")

    if not account_uuids:
        raise HTTPException(status_code=400, detail="Select at least one account to publish to")
    if data.privacy not in ("public", "unlisted", "private"):
        raise HTTPException(status_code=400, detail="Visibility must be public, unlisted or private")

    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    # Every chosen account must be one of this person's own.
    accounts = db.query(Account).filter(Account.id.in_(account_uuids)).all()
    accounts_by_id = {a.id: a for a in accounts}
    for account_uuid in account_uuids:
        account = accounts_by_id.get(account_uuid)
        if account is None or account.user_id != user.id:
            raise HTTPException(status_code=404, detail="Connected account not found")
        if account.platform not in ("youtube", "facebook"):
            raise HTTPException(status_code=400, detail="Unsupported platform on this account")

    # Hard limits of each platform being posted to (an over-long YouTube title does not stop a Facebook-only post).
    for platform in sorted({accounts_by_id[a].platform for a in account_uuids}):
        blockers = [i for i in compliance.check_metadata(data.title, data.description, platform) if i["level"] == "block"]
        if blockers:
            name = compliance.rules(platform)["name"]
            raise HTTPException(status_code=400, detail="; ".join(f"{name}: {b['title']}. {b['fix']}" for b in blockers))

    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]

    # A "both"-platform project can have two independently-assembled videos
    # (different voiceover/music per platform) — each selected account needs
    # the one that matches its own platform, not just whichever is newest.
    video_by_platform: dict[str, Artifact] = {}
    for account_uuid in account_uuids:
        platform = accounts_by_id[account_uuid].platform
        if platform in video_by_platform:
            continue
        video_query = db.query(Artifact).filter(
            Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly",
        )
        if project.platform == "both":
            video_query = video_query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
        video_artifact = video_query.order_by(Artifact.version_number.desc()).first()
        if video_artifact is None:
            raise HTTPException(status_code=400, detail=f"This project has no assembled {platform} video yet")
        video_by_platform[platform] = video_artifact

    scheduled_dt = None
    if data.scheduled_at:
        try:
            scheduled_dt = datetime.fromisoformat(data.scheduled_at)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid scheduled_at — use ISO 8601 (e.g. 2026-08-20T14:30:00)")
        if scheduled_dt.tzinfo is None:
            scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)
        if scheduled_dt <= datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="scheduled_at must be in the future")

    script_text = _latest_script_text(db, job_ids)
    results = []
    for account_uuid in account_uuids:
        account = accounts_by_id[account_uuid]
        features = _snapshot_features(db, job_ids, video_by_platform[account.platform], account.platform, data.title, script_text, scheduled_dt)
        publish_job = PublishJob(
            features=features,
            privacy=data.privacy,
            project_id=project.id,
            account_id=account.id,
            artifact_id=video_by_platform[account.platform].id,
            platform=account.platform,
            status=PublishStatus.scheduled if scheduled_dt else PublishStatus.pending,
            watermark=data.watermark,
            title=data.title,
            description=data.description,
            scheduled_at=scheduled_dt,
        )
        db.add(publish_job)
        db.commit()
        db.refresh(publish_job)

        if scheduled_dt:
            async_result = publish_video.apply_async(kwargs={"publish_job_id": str(publish_job.id)}, eta=scheduled_dt)
        else:
            async_result = publish_video.delay(publish_job_id=str(publish_job.id))
        publish_job.celery_task_id = async_result.id
        db.commit()

        results.append(PublishJobRef(
            publish_job_id=str(publish_job.id), account_id=str(account.id),
            platform=account.platform, status=publish_job.status.value,
        ))

    return results


@router.delete("/{publish_job_id}")
def cancel_publish(publish_job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _owned_publish_job(db, publish_job_id, user)
    if job.status != PublishStatus.scheduled:
        raise HTTPException(status_code=400, detail="Only a scheduled (not-yet-started) publish can be canceled")
    if job.celery_task_id:
        celery_app.control.revoke(job.celery_task_id)
    job.status = PublishStatus.canceled
    db.commit()
    return {"status": "canceled"}


class ComplianceRequest(BaseModel):
    project_id: str
    platform: str = "youtube"
    # Several at once (["youtube", "facebook"]): one report per platform, returned as {"status", "reports": [...]}.
    platforms: list[str] | None = None
    title: str = ""
    description: str = ""


@router.post("/compliance-check")
def compliance_check(data: ComplianceRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Checks the video, title, description and script against each platform's published rules before anything is posted
    (services/compliance.py). With `platforms`, one report per platform: the AI read of the script runs once and is shared."""
    try:
        project_uuid = uuid.UUID(data.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")
    project = get_owned_project(db, project_uuid, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    platforms = [p for p in dict.fromkeys(data.platforms or [data.platform]) if p in ("youtube", "facebook")] or ["youtube"]

    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    script_text = ""
    voice = None
    if job_ids:
        sq = db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.script).order_by(Artifact.created_at.desc()).first()
        if sq is not None:
            try:
                script_text = storage.download_bytes(storage.key_from_storage_url(sq.storage_url)).decode("utf-8", errors="ignore")
            except Exception:
                script_text = ""
        voice = db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.voice).order_by(Artifact.created_at.desc()).first()
    vmeta = (voice.metadata_json or {}) if voice else {}

    since = datetime.now(timezone.utc) - timedelta(days=30)
    others = (
        db.query(Project).filter(Project.user_id == user.id, Project.id != project.id, Project.created_at >= since)
        .order_by(Project.created_at.desc()).limit(40).all()
    )
    recent = [(p.title or "", "") for p in others]
    owned_ids = [p.id for p in db.query(Project.id).filter(Project.user_id == user.id).all()]
    day_ago = datetime.now(timezone.utc) - timedelta(hours=24)
    review, _sensitive = compliance.ai_review(data.title, script_text)

    reports = []
    for platform in platforms:
        video = None
        thumb = None
        if job_ids:
            vq = db.query(Artifact).filter(Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.video, Artifact.stage == "assembly")
            if project.platform == "both":
                vq = vq.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
            video = vq.order_by(Artifact.version_number.desc()).first()
            thumb = db.query(Artifact.id).filter(
                Artifact.job_id.in_(job_ids), Artifact.type == ArtifactType.thumbnail,
                (Artifact.platform == platform) | (Artifact.platform.is_(None)),
            ).first()
        meta = (video.metadata_json or {}) if video else {}
        scenes = meta.get("scenes") or []
        duration = float(scenes[-1]["end"]) if scenes else None
        meta = {**meta, "bg_music": vmeta.get("bg_music"), "music_style": vmeta.get("music_style") if vmeta.get("bg_music") else None}
        uploads_24h = db.query(PublishJob).filter(
            PublishJob.project_id.in_(owned_ids), PublishJob.platform == platform, PublishJob.created_at >= day_ago,
            PublishJob.status != PublishStatus.failed, PublishJob.status != PublishStatus.canceled,
        ).count() if owned_ids else 0

        items = compliance.check_ready(video is not None, thumb is not None, platform)
        items += compliance.check_metadata(data.title, data.description, platform)
        items += compliance.check_video(meta, duration, platform)
        items += compliance.check_repetition(data.title, script_text, recent, uploads_24h, platform)
        items += compliance.review_for(platform, review)
        reports.append(compliance.summarise(items, platform))

    if data.platforms is None:
        return reports[0]
    order = {"block": 2, "warn": 1, "pass": 0}
    return {"status": max((r["status"] for r in reports), key=lambda st: order[st]), "reports": reports}


@router.post("/{publish_job_id}/retry-thumbnail")
def retry_thumbnail(publish_job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Re-sends the project's thumbnail to an already-published YouTube video
    — for when the first attempt was refused (channel not yet verified)."""
    job = _owned_publish_job(db, publish_job_id, user)
    if job.platform != "youtube" or job.status != PublishStatus.published or not job.external_video_id:
        raise HTTPException(status_code=400, detail="Only a published YouTube video can have its thumbnail retried")
    artifact = db.query(Artifact).filter(Artifact.id == job.artifact_id).first()
    account = db.query(Account).filter(Account.id == job.account_id).first()
    thumb = chosen_thumbnail(db, job.project_id, job.platform) if artifact is not None else None
    if account is None or thumb is None:
        raise HTTPException(status_code=400, detail="No thumbnail found for this video — pick one on the Export page first")
    try:
        token = asyncio.run(get_valid_google_access_token(db, account))
        set_thumbnail(token, job.external_video_id, storage.download_bytes(storage.key_from_storage_url(thumb.storage_url)))
    except Exception as e:
        msg = explain_thumbnail_error(e)
        job.error_message = msg
        db.commit()
        raise HTTPException(status_code=400, detail=msg)
    job.error_message = None
    db.commit()
    return {"status": "thumbnail_set"}


@router.get("/{publish_job_id}/status", response_model=PublishStatusResponse)
def get_publish_status(publish_job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _owned_publish_job(db, publish_job_id, user)
    return PublishStatusResponse(
        publish_job_id=str(job.id),
        status=job.status.value,
        platform=job.platform,
        external_url=job.external_url,
        error_message=job.error_message,
        scheduled_at=job.scheduled_at.isoformat() if job.scheduled_at else None,
    )


@router.get("/project/{project_id}", response_model=list[PublishStatusResponse])
def list_project_publishes(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    jobs = (
        db.query(PublishJob)
        .filter(PublishJob.project_id == project.id)
        .order_by(PublishJob.created_at.desc())
        .all()
    )
    return [
        PublishStatusResponse(
            publish_job_id=str(j.id), status=j.status.value, platform=j.platform,
            external_url=j.external_url, error_message=j.error_message,
            scheduled_at=j.scheduled_at.isoformat() if j.scheduled_at else None,
            title=j.title, published_at=j.published_at.isoformat() if j.published_at else None,
        )
        for j in jobs
    ]
