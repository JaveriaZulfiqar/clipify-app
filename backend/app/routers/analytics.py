import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, PublishJob, VideoMetrics, PublishStatus
from app.services.artifacts import get_owned_project
from app.services.analytics import score_hook_strength

router = APIRouter()


class MetricsPoint(BaseModel):
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    watch_time_seconds: float | None
    polled_at: str

    class Config:
        from_attributes = True


class PublishedVideoStats(BaseModel):
    publish_job_id: uuid.UUID
    platform: str
    title: str | None
    external_url: str | None
    published_at: str | None
    latest: MetricsPoint | None
    history: list[MetricsPoint]


class HookScoreRequest(BaseModel):
    topic: str
    hook: str


class HookScoreResponse(BaseModel):
    score: float


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "analytics"}


@router.get("/project/{project_id}", response_model=list[PublishedVideoStats])
def get_project_analytics(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    jobs = (
        db.query(PublishJob)
        .filter(PublishJob.project_id == project.id, PublishJob.status == PublishStatus.published)
        .order_by(PublishJob.published_at.desc())
        .all()
    )

    results = []
    for job in jobs:
        history = (
            db.query(VideoMetrics)
            .filter(VideoMetrics.publish_job_id == job.id)
            .order_by(VideoMetrics.polled_at.asc())
            .all()
        )
        points = [
            MetricsPoint(
                views=m.views, likes=m.likes, comments=m.comments, shares=m.shares,
                watch_time_seconds=m.watch_time_seconds, polled_at=m.polled_at.isoformat(),
            )
            for m in history
        ]
        results.append(PublishedVideoStats(
            publish_job_id=job.id,
            platform=job.platform,
            title=job.title,
            external_url=job.external_url,
            published_at=job.published_at.isoformat() if job.published_at else None,
            latest=points[-1] if points else None,
            history=points,
        ))
    return results


@router.post("/hook-score", response_model=HookScoreResponse)
async def get_hook_score(data: HookScoreRequest, user: User = Depends(get_current_user)):
    try:
        score = await score_hook_strength(data.hook, data.topic)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return HookScoreResponse(score=score)
