import mimetypes
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Project, PipelineJob, Artifact, PipelineStage, PipelineStatus, PublishJob, PublishStatus, BrandKit, Account
from app.services.artifacts import get_latest_video_artifact, thumbnail_history
from app.services import storage

router = APIRouter()


class ProjectCreateRequest(BaseModel):
    title: str
    platform: str = "youtube"
    description: str | None = None
    target_date: date | None = None
    brand_kit_id: str | None = None


class ProjectResponse(BaseModel):
    id: uuid.UUID
    title: str
    platform: str
    description: str | None = None
    target_date: date | None = None
    created_at: datetime
    updated_at: datetime
    job_id: uuid.UUID | None = None
    current_stage: str | None = None
    status: str | None = None
    # `status` above only ever reflects the pipeline (script/voice/assembly)
    # job — a project that's fully assembled AND published still shows
    # "complete" there with zero sign it was ever posted anywhere. These
    # fields answer "what does this project actually have" independent of
    # that, so the Projects page can show real history instead of just the
    # last pipeline run's outcome.
    has_script: bool = False
    has_voice: bool = False
    has_video: bool = False
    published_platforms: list[str] = []
    # Every channel or Page this project's video is live on, newest first, so the Projects page can group projects by where
    # they went: [{"platform", "account_id", "account_name", "published_at"}].
    published_to: list[dict] = []
    brand_kit_id: str | None = None
    # The thumbnail that goes out (for the project card) and how many different thumbnails the project has had.
    thumbnail_id: str | None = None
    thumbnail_count: int = 0

    class Config:
        from_attributes = True


class ArtifactResponse(BaseModel):
    id: uuid.UUID
    stage: str
    type: str
    version_number: int
    storage_url: str
    platform: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


def _get_owned_project(db: Session, project_id: uuid.UUID, user: User) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your project")
    return project


def _project_response(db: Session, project: Project, job: PipelineJob | None) -> ProjectResponse:
    has_script = has_voice = has_video = False
    if job is not None:
        artifact_types = {
            t for (t,) in db.query(Artifact.type).filter(Artifact.job_id == job.id).distinct().all()
        }
        has_script = "script" in artifact_types
        has_voice = "voice" in artifact_types
        has_video = "video" in artifact_types

    rows = (
        db.query(PublishJob.platform, PublishJob.account_id, Account.display_name, PublishJob.published_at)
        .outerjoin(Account, Account.id == PublishJob.account_id)
        .filter(PublishJob.project_id == project.id, PublishJob.status == PublishStatus.published)
        .order_by(PublishJob.published_at.desc().nullslast())
        .all()
    )
    published_platforms = list(dict.fromkeys(r[0] for r in rows))
    published_to, seen = [], set()
    for platform, account_id, name, when in rows:
        key = (platform, account_id)
        if key in seen:
            continue
        seen.add(key)
        published_to.append({"platform": platform, "account_id": str(account_id) if account_id else None,
                             "account_name": name, "published_at": when.isoformat() if when else None})

    thumbs = thumbnail_history(db, project)
    shown = next((t for t in thumbs if t["chosen"]), thumbs[0] if thumbs else None)
    return ProjectResponse(
        thumbnail_id=shown["artifact_id"] if shown else None,
        thumbnail_count=len(thumbs),
        id=project.id,
        title=project.title,
        platform=project.platform,
        description=project.description,
        target_date=project.target_date,
        created_at=project.created_at,
        updated_at=project.updated_at,
        job_id=job.id if job else None,
        current_stage=job.current_stage.value if job else None,
        status=job.status.value if job else None,
        has_script=has_script,
        has_voice=has_voice,
        has_video=has_video,
        published_platforms=published_platforms,
        published_to=published_to,
        brand_kit_id=str(project.brand_kit_id) if project.brand_kit_id else None,
    )


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "projects"}


@router.post("", response_model=ProjectResponse)
def create_project(
    data: ProjectCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not data.title.strip():
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    brand_kit_uuid = None
    if data.brand_kit_id:
        try:
            brand_kit_uuid = uuid.UUID(data.brand_kit_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid brand_kit_id")
        kit = db.query(BrandKit).filter(BrandKit.id == brand_kit_uuid, BrandKit.user_id == user.id).first()
        if kit is None:
            raise HTTPException(status_code=404, detail="Brand kit not found")

    project = Project(
        user_id=user.id,
        title=data.title.strip(),
        platform=data.platform,
        description=(data.description or "").strip() or None,
        target_date=data.target_date,
        brand_kit_id=brand_kit_uuid,
    )
    db.add(project)
    db.flush()

    # Every project gets one pipeline job at creation — the thing Input/Script/
    # Voice generation attaches Artifact rows to as the user works through it.
    job = PipelineJob(project_id=project.id, current_stage=PipelineStage.input, status=PipelineStatus.pending)
    db.add(job)
    db.commit()
    db.refresh(project)
    db.refresh(job)
    return _project_response(db, project, job)


@router.get("", response_model=list[ProjectResponse])
def list_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    projects = (
        db.query(Project)
        .filter(Project.user_id == user.id)
        .order_by(Project.updated_at.desc())
        .all()
    )
    result = []
    for project in projects:
        latest_job = (
            db.query(PipelineJob)
            .filter(PipelineJob.project_id == project.id)
            .order_by(PipelineJob.created_at.desc())
            .first()
        )
        result.append(_project_response(db, project, latest_job))
    return result


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, user)
    latest_job = (
        db.query(PipelineJob)
        .filter(PipelineJob.project_id == project.id)
        .order_by(PipelineJob.created_at.desc())
        .first()
    )
    return _project_response(db, project, latest_job)


@router.get("/{project_id}/versions", response_model=list[ArtifactResponse])
def get_project_versions(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = _get_owned_project(db, project_id, user)
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    if not job_ids:
        return []
    artifacts = (
        db.query(Artifact)
        .filter(Artifact.job_id.in_(job_ids))
        .order_by(Artifact.stage, Artifact.version_number.desc())
        .all()
    )
    return [
        ArtifactResponse(
            id=a.id, stage=a.stage, type=a.type.value if hasattr(a.type, "value") else str(a.type),
            version_number=a.version_number, storage_url=a.storage_url, platform=a.platform,
            created_at=a.created_at, note=(a.metadata_json or {}).get("version_note"),
        )
        for a in artifacts
    ]


@router.get("/{project_id}/thumbnails")
def get_project_thumbnails(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The project's thumbnail history for the gallery: every distinct picture, newest first, the chosen one marked."""
    project = _get_owned_project(db, project_id, user)
    return {"project_id": str(project.id), "title": project.title, "platform": project.platform, "thumbnails": thumbnail_history(db, project)}


@router.get("/{project_id}/versions/{artifact_id}/download")
def download_artifact(
    project_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _get_owned_project(db, project_id, user)
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id == project.id).all()]
    artifact = db.query(Artifact).filter(Artifact.id == artifact_id, Artifact.job_id.in_(job_ids)).first()
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    key = storage.key_from_storage_url(artifact.storage_url)
    data = storage.download_bytes(key)
    filename = key.rsplit("/", 1)[-1]
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


class PublishedPlace(BaseModel):
    platform: str
    account_id: str | None
    account_name: str | None      # None when that account was disconnected later
    external_url: str | None
    published_at: datetime | None


class ReuseResponse(BaseModel):
    project_id: str
    title: str
    platform: str                 # the project's own platform setting ("youtube" | "facebook" | "both")
    video_platforms: list[str]    # which platform's video exists and can be edited
    published: list[PublishedPlace]


@router.get("/{project_id}/reuse", response_model=ReuseResponse)
def reuse_info(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything the app needs to reopen an earlier video for editing (Video Assembly's scene editor) and publishing again,
    to the same account or another one: which platform's video exists, and where it was already published."""
    project = _get_owned_project(db, project_id, user)
    wanted = ("youtube", "facebook") if project.platform == "both" else (project.platform,)
    video_platforms = [p for p in wanted if get_latest_video_artifact(db, project, p if project.platform == "both" else None) is not None]
    if not video_platforms:
        raise HTTPException(status_code=400, detail="This project has no finished video yet, so there is nothing to edit. Open it in Video Assembly to build one.")
    rows = (
        db.query(PublishJob, Account)
        .outerjoin(Account, Account.id == PublishJob.account_id)
        .filter(PublishJob.project_id == project.id, PublishJob.status == PublishStatus.published)
        .order_by(PublishJob.published_at.desc())
        .all()
    )
    return ReuseResponse(
        project_id=str(project.id), title=project.title, platform=project.platform, video_platforms=video_platforms,
        published=[PublishedPlace(platform=j.platform, account_id=str(a.id) if a else None, account_name=a.display_name if a else None,
                                  external_url=j.external_url, published_at=j.published_at) for j, a in rows],
    )

