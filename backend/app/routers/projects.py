import mimetypes
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Project, PipelineJob, Artifact, PipelineStage, PipelineStatus
from app.services import storage

router = APIRouter()


class ProjectCreateRequest(BaseModel):
    title: str
    platform: str = "youtube"


class ProjectResponse(BaseModel):
    id: uuid.UUID
    title: str
    platform: str
    created_at: datetime
    updated_at: datetime
    job_id: uuid.UUID | None = None
    current_stage: str | None = None
    status: str | None = None

    class Config:
        from_attributes = True


class ArtifactResponse(BaseModel):
    id: uuid.UUID
    stage: str
    type: str
    version_number: int
    storage_url: str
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


def _project_response(project: Project, job: PipelineJob | None) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        title=project.title,
        platform=project.platform,
        created_at=project.created_at,
        updated_at=project.updated_at,
        job_id=job.id if job else None,
        current_stage=job.current_stage.value if job else None,
        status=job.status.value if job else None,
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

    project = Project(user_id=user.id, title=data.title.strip(), platform=data.platform)
    db.add(project)
    db.flush()

    # Every project gets one pipeline job at creation — the thing Input/Script/
    # Voice generation attaches Artifact rows to as the user works through it.
    job = PipelineJob(project_id=project.id, current_stage=PipelineStage.input, status=PipelineStatus.pending)
    db.add(job)
    db.commit()
    db.refresh(project)
    db.refresh(job)
    return _project_response(project, job)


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
        result.append(_project_response(project, latest_job))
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
    return _project_response(project, latest_job)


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
    return artifacts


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
