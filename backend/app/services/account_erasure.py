"""Deletes one person and everything Clipify holds about them: the "delete my account and data" button.

Why it exists: the Privacy page promises that the person can remove their data, and Google's rules for apps that use YouTube data
expect the same. Order matters because of foreign keys: rows that point at others go first (stats, analyses, publish records, shares,
artifacts, pipeline jobs), then projects, then the brand kits and accounts they referenced, and the user last. Stored files are removed
from object storage on a best-effort basis (a missing file is not a failure), and the YouTube permission is revoked at Google so the
stored token stops working even if a copy exists elsewhere.
"""
import logging

import httpx
from sqlalchemy.orm import Session

from app.models import (
    Account, Artifact, BrandKit, PipelineJob, Preference, Project, ProjectShare, PublishJob, Template, TokenBlocklist,
    User, VideoInsight, VideoMetrics,
)
from app.services import storage

log = logging.getLogger(__name__)
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"


def _revoke_google_tokens(accounts: list[Account]) -> int:
    done = 0
    for a in accounts:
        token = a.refresh_token or a.access_token
        if a.platform != "youtube" or not token:
            continue
        try:
            r = httpx.post(GOOGLE_REVOKE_URL, data={"token": token}, timeout=8)
            done += int(r.status_code == 200)
        except httpx.HTTPError as e:
            log.warning("could not revoke a Google token during account deletion: %s", e)
    return done


def _delete_files(urls: list[str | None]) -> int:
    removed = 0
    for url in urls:
        if not url:
            continue
        try:
            storage.delete_object(storage.key_from_storage_url(url))
            removed += 1
        except Exception:  # noqa: BLE001 - a stored file that cannot be removed must not stop the erasure of the data rows
            log.warning("could not delete a stored file during account deletion")
    return removed


def erase_user(db: Session, user: User) -> dict:
    """Removes the user's rows and files. The caller has already checked who is asking."""
    accounts = db.query(Account).filter(Account.user_id == user.id).all()
    revoked = _revoke_google_tokens(accounts)

    project_ids = [p.id for p in db.query(Project.id).filter(Project.user_id == user.id).all()]
    job_ids = [j.id for j in db.query(PipelineJob.id).filter(PipelineJob.project_id.in_(project_ids)).all()] if project_ids else []
    publish_ids = [j.id for j in db.query(PublishJob.id).filter(PublishJob.project_id.in_(project_ids)).all()] if project_ids else []
    kits = db.query(BrandKit).filter(BrandKit.user_id == user.id).all()

    urls = [a.storage_url for a in db.query(Artifact).filter(Artifact.job_id.in_(job_ids)).all()] if job_ids else []
    urls += [u for k in kits for u in (k.watermark_url, k.intro_url, k.outro_url)]
    urls.append(user.avatar_url)           # a stored image; anything that is not a storage URL is skipped by _delete_files

    if publish_ids:
        db.query(VideoMetrics).filter(VideoMetrics.publish_job_id.in_(publish_ids)).delete(synchronize_session=False)
        db.query(VideoInsight).filter(VideoInsight.publish_job_id.in_(publish_ids)).delete(synchronize_session=False)
        db.query(PublishJob).filter(PublishJob.id.in_(publish_ids)).delete(synchronize_session=False)
    if project_ids:
        db.query(ProjectShare).filter(ProjectShare.project_id.in_(project_ids)).delete(synchronize_session=False)
    db.query(ProjectShare).filter(ProjectShare.created_by == user.id).delete(synchronize_session=False)
    if job_ids:
        db.query(Artifact).filter(Artifact.job_id.in_(job_ids)).delete(synchronize_session=False)
        db.query(PipelineJob).filter(PipelineJob.id.in_(job_ids)).delete(synchronize_session=False)
    if project_ids:
        db.query(Project).filter(Project.id.in_(project_ids)).delete(synchronize_session=False)
    db.query(BrandKit).filter(BrandKit.user_id == user.id).delete(synchronize_session=False)
    db.query(Template).filter(Template.user_id == user.id).delete(synchronize_session=False)
    db.query(Preference).filter(Preference.user_id == user.id).delete(synchronize_session=False)
    db.query(Account).filter(Account.user_id == user.id).delete(synchronize_session=False)
    db.query(TokenBlocklist).filter(TokenBlocklist.user_id == user.id).delete(synchronize_session=False)
    db.query(User).filter(User.id == user.id).delete(synchronize_session=False)
    db.commit()

    files = _delete_files(urls)
    return {"projects": len(project_ids), "published_videos": len(publish_ids), "files_removed": files, "google_permissions_revoked": revoked}
