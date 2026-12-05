import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Account, PublishJob, VideoMetrics, PublishStatus, Project
from app.services.artifacts import get_owned_project
from app.services.analytics import score_hook_strength, fetch_facebook_comments, fetch_youtube_top_comments, generate_content_suggestions
from app.services.token_refresh import get_valid_google_access_token
from app.services import rate_limit, performance_model, prediction_check
from app.services.llm_errors import as_http_error
from app.services.video_history import analyze_video, history_for_user, insight_to_dict, latest_insights, metric_trends, with_comparison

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


class SuggestionsResponse(BaseModel):
    suggestions: list[str]
    based_on: str


@router.get("/project/{project_id}/suggestions", response_model=SuggestionsResponse)
async def get_project_suggestions(project_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = get_owned_project(db, project_id, user)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    job = (
        db.query(PublishJob)
        .filter(PublishJob.project_id == project.id, PublishJob.status == PublishStatus.published)
        .order_by(PublishJob.published_at.desc())
        .first()
    )
    if job is None:
        raise HTTPException(status_code=400, detail="No published video yet for this project — publish one first to get suggestions.")

    history = (
        db.query(VideoMetrics)
        .filter(VideoMetrics.publish_job_id == job.id)
        .order_by(VideoMetrics.polled_at.asc())
        .all()
    )
    if len(history) >= 2:
        first, last = history[0], history[-1]
        trend = (
            f"views {first.views or 0} → {last.views or 0}, likes {first.likes or 0} → {last.likes or 0}, "
            f"comments {first.comments or 0} → {last.comments or 0} across {len(history)} polls"
        )
    elif history:
        trend = f"views {history[-1].views or 0}, likes {history[-1].likes or 0} (only one data point so far — check back after the next hourly poll)"
    else:
        trend = "no metrics collected yet"

    comments: list[str] = []
    if job.platform in ("youtube", "facebook") and job.external_video_id:
        account = db.query(Account).filter(Account.id == job.account_id).first()
        if account:
            try:
                if job.platform == "youtube":
                    access_token = await get_valid_google_access_token(db, account)
                    comments = await fetch_youtube_top_comments(access_token, job.external_video_id)
                else:
                    comments = await fetch_facebook_comments(account.access_token, job.external_video_id)
            except Exception:
                comments = []  # best-effort — a revoked token or disabled comments shouldn't block suggestions

    try:
        suggestions = await generate_content_suggestions(job.title or "Untitled", project.title, trend, comments)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))

    based_on = f"{job.platform} · {trend} · {len(comments)} comment(s) reviewed"
    return SuggestionsResponse(suggestions=suggestions, based_on=based_on)


# Widely-cited general best-practice windows — the fallback shown until a
# user has enough of their own published+measured history to personalize
# from. Hour is in whatever timezone the server stores published_at in
# (UTC) — good enough for a rough suggestion, not claimed as precise.
GENERIC_POSTING_SUGGESTIONS = {
    "youtube": {"hour": 18, "label": "Weekdays around 6:00 PM — a general best-practice window for YouTube Shorts"},
    "facebook": {"hour": 13, "label": "Weekdays around 1:00 PM — a general best-practice window for Facebook Reels"},
}
MIN_PUBLISHED_FOR_TIME_SUGGESTION = 3
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class SuggestedTimeResponse(BaseModel):
    platform: str
    personalized: bool
    hour: int  # 0-23
    day_of_week: int | None  # 0=Monday .. 6=Sunday, None = no single standout day
    label: str


@router.get("/suggested-time", response_model=SuggestedTimeResponse)
def suggested_time(platform: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if platform not in ("youtube", "facebook"):
        raise HTTPException(status_code=400, detail="platform must be 'youtube' or 'facebook'")

    def _generic() -> SuggestedTimeResponse:
        g = GENERIC_POSTING_SUGGESTIONS[platform]
        return SuggestedTimeResponse(platform=platform, personalized=False, hour=g["hour"], day_of_week=None, label=g["label"])

    jobs = (
        db.query(PublishJob)
        .join(Project, Project.id == PublishJob.project_id)
        .filter(
            Project.user_id == user.id, PublishJob.platform == platform,
            PublishJob.status == PublishStatus.published, PublishJob.published_at.isnot(None),
        )
        .all()
    )
    if len(jobs) < MIN_PUBLISHED_FOR_TIME_SUGGESTION:
        return _generic()

    # Velocity proxy: the metrics snapshot closest to (but not past) 24h
    # after publish — early traction correlates with posting time better
    # than lifetime total views would (a video published at a bad time can
    # still accumulate views for weeks afterward).
    scored: list[tuple[PublishJob, int]] = []
    for job in jobs:
        history = (
            db.query(VideoMetrics)
            .filter(VideoMetrics.publish_job_id == job.id)
            .order_by(VideoMetrics.polled_at)
            .all()
        )
        if not history:
            continue
        cutoff = job.published_at + timedelta(hours=24)
        candidates = [m for m in history if m.polled_at <= cutoff]
        snapshot = candidates[-1] if candidates else history[0]
        scored.append((job, snapshot.views or 0))

    if not scored:
        return _generic()

    # Hour-of-day isn't linear (23 and 1 are numerically far apart but only
    # 2 hours apart on a clock) — bucketing by exact hour and picking the
    # highest-scoring bucket sidesteps averaging across the wrap-around.
    hour_scores: dict[int, int] = {}
    day_scores: dict[int, int] = {}
    for job, views in scored:
        hour_scores[job.published_at.hour] = hour_scores.get(job.published_at.hour, 0) + views
        day_scores[job.published_at.weekday()] = day_scores.get(job.published_at.weekday(), 0) + views

    best_hour = max(hour_scores, key=lambda h: hour_scores[h])
    best_day = max(day_scores, key=lambda d: day_scores[d]) if day_scores else None
    day_label = f"{DAY_NAMES[best_day]}s" if best_day is not None else "Any day"

    return SuggestedTimeResponse(
        platform=platform, personalized=True, hour=best_hour, day_of_week=best_day,
        label=f"{day_label} around {best_hour:02d}:00 — based on your own {len(scored)} published {platform} video(s)",
    )


@router.get("/insights")
def list_insights(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Every published video with its numbers, how it compares with the creator's other videos, and the latest audience analysis."""
    items = [i for i in history_for_user(db, user, 30) if i["status"] == "published"]
    ids = [uuid.UUID(i["publish_job_id"]) for i in items]
    latest = latest_insights(db, ids)
    trends = metric_trends(db, ids)
    return [
        {"video": with_comparison(i, items), "insight": insight_to_dict(latest.get(uuid.UUID(i["publish_job_id"]))),
         "trend": trends.get(uuid.UUID(i["publish_job_id"]), [])}
        for i in items
    ]


@router.post("/insights/{publish_job_id}/analyze", dependencies=[Depends(rate_limit.limit("insights", 10, 3600))])
async def analyze_now(publish_job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reads the newest comments on one published video and asks the model for sentiment, themes, questions and suggestions."""
    job = (
        db.query(PublishJob).join(Project, Project.id == PublishJob.project_id)
        .filter(PublishJob.id == publish_job_id, Project.user_id == user.id).first()
    )
    if job is None or job.status != PublishStatus.published:
        raise HTTPException(status_code=404, detail="Published video not found")
    try:
        row = await analyze_video(db, user, job)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # noqa: BLE001
        raise as_http_error(e, "The audience analysis")
    return insight_to_dict(row)


@router.get("/prediction-check")
def prediction_check_route(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The model's estimate for each of the person's published videos next to what the video really earned (services/prediction_check.py)."""
    jobs = (
        db.query(PublishJob).join(Project, Project.id == PublishJob.project_id)
        .filter(Project.user_id == user.id, PublishJob.status == PublishStatus.published, PublishJob.platform == "youtube")   # the model learned from YouTube
        .order_by(PublishJob.published_at.desc()).limit(60).all()
    )
    rows = []
    for job in jobs:
        latest = db.query(VideoMetrics).filter(VideoMetrics.publish_job_id == job.id).order_by(VideoMetrics.polled_at.desc()).first()
        rows.append({"id": job.id, "title": job.title, "platform": job.platform, "published_at": job.published_at,
                     "views": latest.views if latest else None, "features": job.features})
    return prediction_check.compare(rows)


class PredictRequest(BaseModel):
    title: str
    duration_s: float | None = None
    scheduled_at: str | None = None      # ISO time the video will go out, if scheduled


@router.post("/predict")
def predict_performance(data: PredictRequest, user: User = Depends(get_current_user)):
    """Estimate (not a promise) whether this title / length / posting time will land below, near or above the channel's usual
    video, with the factors behind it. `available` is false until a model has been trained (services/performance_model.py)."""
    hour = weekday = None
    if data.scheduled_at:
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(data.scheduled_at.replace("Z", "+00:00"))
            hour, weekday = dt.hour, dt.weekday()
        except ValueError:
            pass
    return performance_model.predict(data.title[:200], data.duration_s, hour, weekday)
