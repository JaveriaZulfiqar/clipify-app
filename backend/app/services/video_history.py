"""A creator's earlier videos in one list: when each went out, its title and topic, and its latest numbers.

Shown before a new video is made (so the creator sees exactly what was posted, when, and on what subject) and used by the
audience analysis to compare a video with the creator's own history.
"""
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Account, Artifact, ArtifactType, PipelineJob, Project, PublishJob, PublishStatus, User, VideoInsight, VideoMetrics
from app.services import insights
from app.services.analytics import fetch_facebook_comments, fetch_youtube_top_comments, pull_facebook_stats, pull_youtube_stats
from app.services.token_refresh import get_valid_google_access_token

HISTORY_STATUSES = (PublishStatus.published, PublishStatus.scheduled)


def shape_item(job: PublishJob, project: Project, topic: str, metric: VideoMetrics | None, now: datetime | None = None,
               account_name: str | None = None) -> dict:
    """One history row as a plain dict (pure function: no database access). `account_name` is the channel or Page it went to
    (None when that account was disconnected later)."""
    views = metric.views if metric else None
    likes = metric.likes if metric else None
    comments = metric.comments if metric else None
    when = job.published_at or job.scheduled_at or job.created_at
    return {
        "publish_job_id": str(job.id),
        "project_id": str(project.id),
        "title": job.title or project.title,
        "topic": topic,
        "platform": job.platform,
        "account_id": str(job.account_id) if getattr(job, "account_id", None) else None,
        "account_name": account_name,
        "status": job.status.value if hasattr(job.status, "value") else str(job.status),
        "external_url": job.external_url,
        "when": when.isoformat() if when else None,
        "published_at": job.published_at.isoformat() if job.published_at else None,
        "scheduled_at": job.scheduled_at.isoformat() if job.scheduled_at else None,
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagement_rate": insights.engagement_rate(views, likes, comments),
        "views_per_day": insights.views_per_day(views, job.published_at, now) if job.published_at else None,
    }


def _topics(db: Session, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Each project's topic: the topic saved with its newest script, or the project title when there is no script."""
    if not project_ids:
        return {}
    job_to_project = {j.id: j.project_id for j in db.query(PipelineJob).filter(PipelineJob.project_id.in_(project_ids)).all()}
    out: dict[uuid.UUID, str] = {}
    if job_to_project:
        scripts = (
            db.query(Artifact)
            .filter(Artifact.job_id.in_(job_to_project.keys()), Artifact.type == ArtifactType.script)
            .order_by(Artifact.created_at.desc())
            .all()
        )
        for a in scripts:
            pid = job_to_project[a.job_id]
            topic = (a.metadata_json or {}).get("topic")
            if pid not in out and topic:
                out[pid] = str(topic)
    return out


def _latest_metrics(db: Session, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, VideoMetrics]:
    if not job_ids:
        return {}
    out: dict[uuid.UUID, VideoMetrics] = {}
    for m in db.query(VideoMetrics).filter(VideoMetrics.publish_job_id.in_(job_ids)).order_by(VideoMetrics.polled_at.desc()).all():
        out.setdefault(m.publish_job_id, m)
    return out


TREND_POINTS = 24


def thin(points: list, keep: int = TREND_POINTS) -> list:
    """At most `keep` points, evenly spread, always keeping the first and the newest (hourly polls add up fast)."""
    if len(points) <= keep:
        return points
    step = (len(points) - 1) / (keep - 1)
    return [points[round(i * step)] for i in range(keep)]


def metric_trends(db: Session, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    """Views, likes and comments over time for each video, oldest first, for the small charts on Analytics."""
    out: dict[uuid.UUID, list[dict]] = {}
    if not job_ids:
        return out
    rows = db.query(VideoMetrics).filter(VideoMetrics.publish_job_id.in_(job_ids)).order_by(VideoMetrics.polled_at.asc()).all()
    for m in rows:
        out.setdefault(m.publish_job_id, []).append(
            {"at": m.polled_at.isoformat() if m.polled_at else None, "views": m.views, "likes": m.likes, "comments": m.comments})
    return {k: thin(v) for k, v in out.items()}


def history_for_user(db: Session, user: User, limit: int = 50, now: datetime | None = None) -> list[dict]:
    """The user's published and scheduled videos, newest first."""
    rows = (
        db.query(PublishJob, Project)
        .join(Project, Project.id == PublishJob.project_id)
        .filter(Project.user_id == user.id, PublishJob.status.in_(HISTORY_STATUSES))
        .all()
    )
    rows.sort(key=lambda r: r[0].published_at or r[0].scheduled_at or r[0].created_at, reverse=True)
    rows = rows[: max(1, min(limit, 200))]
    topics = _topics(db, list({p.id for _, p in rows}))
    metrics = _latest_metrics(db, [j.id for j, _ in rows])
    account_ids = list({j.account_id for j, _ in rows if j.account_id})
    names = {a.id: a.display_name for a in db.query(Account).filter(Account.id.in_(account_ids)).all()} if account_ids else {}
    return [shape_item(j, p, topics.get(p.id, p.title), metrics.get(j.id), now, names.get(j.account_id)) for j, p in rows]


def same_account(a: dict, b: dict) -> bool:
    """Two videos count as the same audience when they went to the same channel/Page. Two channels can differ in size by 100x,
    so comparing across them would say nothing. When either account is unknown (disconnected since), fall back to the platform."""
    if a.get("platform") != b.get("platform"):
        return False
    if a.get("account_id") and b.get("account_id"):
        return a["account_id"] == b["account_id"]
    return True


def with_comparison(item: dict, all_items: list[dict]) -> dict:
    """The item plus how it compares with the creator's other published videos ON THE SAME CHANNEL OR PAGE: a Facebook Reel is never
    judged against YouTube numbers (the platforms count differently), and one channel is never judged against another one's audience."""
    others = [i for i in all_items if i["publish_job_id"] != item["publish_job_id"] and i["status"] == "published" and same_account(i, item)]
    return {**item, "comparison": insights.compare(item, insights.baseline(others))}


def insight_to_dict(row: VideoInsight | None) -> dict | None:
    if row is None:
        return None
    return {
        "analyzed_at": row.analyzed_at.isoformat() if row.analyzed_at else None,
        "comments_analyzed": row.comments_analyzed,
        "sentiment": row.sentiment or {"positive": 0, "neutral": 0, "negative": 0},
        "languages": row.languages or {},
        "unread": max(0, (row.comments_analyzed or 0) - sum((row.sentiment or {}).values())),
        "themes": row.themes or [],
        "questions": row.questions or [],
        "suggestions": row.suggestions or [],
    }


def latest_insights(db: Session, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, VideoInsight]:
    out: dict[uuid.UUID, VideoInsight] = {}
    if job_ids:
        for r in db.query(VideoInsight).filter(VideoInsight.publish_job_id.in_(job_ids)).order_by(VideoInsight.analyzed_at.desc()).all():
            out.setdefault(r.publish_job_id, r)
    return out


async def refresh_stats(db: Session, job: PublishJob) -> bool:
    """Reads the video's current counters from its platform and stores them as a new VideoMetrics row. Best effort: False when it
    could not (no account, revoked token, video gone, permission not granted), so the caller carries on with the numbers it has."""
    if job.platform not in ("youtube", "facebook") or not job.external_video_id:
        return False
    account = db.query(Account).filter(Account.id == job.account_id).first()
    if account is None:
        return False
    try:
        if job.platform == "youtube":
            token = await get_valid_google_access_token(db, account)
            stats = await pull_youtube_stats(token, job.external_video_id)
        else:
            stats = await pull_facebook_stats(job.external_video_id, account.access_token)
        db.add(VideoMetrics(publish_job_id=job.id, views=stats.get("views"), likes=stats.get("likes"), comments=stats.get("comments"),
                            shares=stats.get("shares"), watch_time_seconds=stats.get("watch_time_seconds")))
        db.commit()
        return True
    except Exception:  # noqa: BLE001
        db.rollback()
        return False


async def analyze_video(db: Session, user: User, job: PublishJob) -> VideoInsight:
    """Reads a published video's newest comments, compares its numbers with the creator's earlier videos, asks the model for
    an analysis and stores it. Comment reading is best-effort: with no token or no comments the analysis rests on the numbers."""
    await refresh_stats(db, job)        # numbers as of now, not as of the last hourly poll
    items = history_for_user(db, user, 50)
    current = next((i for i in items if i["publish_job_id"] == str(job.id)), None)
    if current is None:
        raise ValueError("This video is not in the history (only published and scheduled videos are analysed).")
    current = with_comparison(current, items)
    earlier = [
        i for i in items
        if i["publish_job_id"] != current["publish_job_id"] and i["status"] == "published" and same_account(i, current)
        and (i["published_at"] or "") < (current["published_at"] or "9999")
    ]
    comments: list[str] = []
    account = db.query(Account).filter(Account.id == job.account_id).first() if job.external_video_id else None
    if account is not None:
        try:
            if job.platform == "youtube":
                token = await get_valid_google_access_token(db, account)
                comments = await fetch_youtube_top_comments(token, job.external_video_id, insights.MAX_COMMENTS_SENT, order="time")
            elif job.platform == "facebook":
                comments = await fetch_facebook_comments(account.access_token, job.external_video_id, insights.MAX_COMMENTS_SENT)
        except Exception:  # noqa: BLE001 - a revoked token or disabled comments must not block the analysis
            comments = []
    result = await insights.analyze(current, earlier, comments)
    row = VideoInsight(
        publish_job_id=job.id,
        comments_analyzed=len([c for c in comments if str(c).strip()][:insights.MAX_COMMENTS_SENT]),
        comments_total=current["comments"],
        views=current["views"],
        likes=current["likes"],
        engagement_rate=current["engagement_rate"],
        sentiment=result["sentiment"],
        languages=result.get("languages"),
        themes=result["themes"],
        questions=result["questions"],
        suggestions=result["suggestions"],
        comparison=current["comparison"],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
