"""Module 8 — iterative refinement. Deliberately built as a thin state/
navigation layer on top of the Phase 0 PipelineJob/Artifact model rather
than a LangGraph graph: PipelineJob.current_stage + .status (including
`awaiting_feedback`) already encode exactly the resumable-at-any-stage state
Module 8 needs, and Artifact is already append-only/versioned. A second
persistence layer (LangGraph's own Postgres checkpointer) would duplicate
that state rather than add capability. Actual regeneration-with-feedback
happens through the existing /script/generate (current_script + user_prompt),
/voice/generate, and /video/assemble endpoints — this router aggregates
their output into one cross-stage view and gates stage transitions.
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Artifact, ArtifactType, PipelineJob, PipelineStage, PipelineStatus
from app.services.artifacts import get_owned_project, get_or_create_job, get_owned_job

router = APIRouter()

# assembly folds in editing/visual_improvement (Phase 2 decision — one render
# pass, not three) so the real navigable sequence skips straight to "done".
STAGE_SEQUENCE = ["input", "script", "voice", "assembly", "done"]
STAGE_ARTIFACT_TYPE = {
    "script": ArtifactType.script,
    "voice": ArtifactType.voice,
    "assembly": ArtifactType.video,
}
# What must already have a saved artifact before advancing *to* this stage.
PREREQUISITES = {
    "script": [],
    "voice": ["script"],
    "assembly": ["voice"],
    "done": ["assembly"],
}


class ArtifactSummary(BaseModel):
    id: uuid.UUID
    version_number: int
    storage_url: str
    artifact_metadata: dict | None
    created_at: datetime

    class Config:
        from_attributes = True


class StageState(BaseModel):
    latest: ArtifactSummary | None
    version_count: int


class PipelineStateResponse(BaseModel):
    job_id: uuid.UUID
    project_id: uuid.UUID
    current_stage: str
    status: str
    stages: dict[str, StageState]


class AdvanceRequest(BaseModel):
    to_stage: str


def _stage_state(db: Session, job_id: uuid.UUID, stage: str, platform: str | None = None) -> StageState:
    artifact_type = STAGE_ARTIFACT_TYPE[stage]
    query = db.query(Artifact).filter(
        # Both filters matter: "assembly" and "export" artifacts share
        # ArtifactType.video, so type alone would pull export variants into
        # this stage's view too.
        Artifact.job_id == job_id, Artifact.type == artifact_type, Artifact.stage == stage,
    )
    if platform:
        # None-platform rows are pre-dual-platform-feature artifacts (or any
        # single-platform project's) — still the right thing to show.
        query = query.filter((Artifact.platform == platform) | (Artifact.platform.is_(None)))
    artifacts = query.order_by(Artifact.version_number.desc()).all()
    latest = artifacts[0] if artifacts else None
    return StageState(
        latest=ArtifactSummary(
            id=latest.id,
            version_number=latest.version_number,
            storage_url=latest.storage_url,
            artifact_metadata=latest.metadata_json,
            created_at=latest.created_at,
        ) if latest else None,
        version_count=len(artifacts),
    )


def _build_state(db: Session, job: PipelineJob, platform: str | None = None) -> PipelineStateResponse:
    return PipelineStateResponse(
        job_id=job.id,
        project_id=job.project_id,
        current_stage=job.current_stage.value,
        status=job.status.value,
        stages={stage: _stage_state(db, job.id, stage, platform) for stage in STAGE_ARTIFACT_TYPE},
    )


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "pipeline"}


@router.get("/by-project/{project_id}", response_model=PipelineStateResponse)
def get_state_by_project(
    project_id: uuid.UUID, platform: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    job = get_or_create_job(db, project)
    db.commit()
    return _build_state(db, job, platform if project.platform == "both" else None)


@router.get("/{job_id}/state", response_model=PipelineStateResponse)
def get_state(job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = get_owned_job(db, job_id, user)
    return _build_state(db, job)


@router.post("/{job_id}/advance", response_model=PipelineStateResponse)
def advance(job_id: uuid.UUID, data: AdvanceRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = get_owned_job(db, job_id, user)

    if data.to_stage not in STAGE_SEQUENCE:
        raise HTTPException(status_code=400, detail=f"Unknown stage '{data.to_stage}'")

    for prereq in PREREQUISITES.get(data.to_stage, []):
        if _stage_state(db, job.id, prereq).latest is None:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot advance to '{data.to_stage}' — no {prereq} artifact yet",
            )

    job.current_stage = PipelineStage(data.to_stage)
    job.status = PipelineStatus.complete if data.to_stage == "done" else PipelineStatus.running
    db.commit()
    db.refresh(job)
    return _build_state(db, job)
