"""Writes this app's own published videos and their latest numbers to a CSV in the format train_performance_model.py reads.

    docker compose exec -T app python scripts/export_own_videos.py > own_videos.csv
"""
import csv
import sys

from app.database import SessionLocal
from app.models import Project, PublishJob, PublishStatus, VideoMetrics

db = SessionLocal()
w = csv.writer(sys.stdout)
w.writerow(["channel", "title", "views", "duration_s", "published_at"])
for job, project in db.query(PublishJob, Project).join(Project, Project.id == PublishJob.project_id).filter(PublishJob.status == PublishStatus.published).all():
    m = db.query(VideoMetrics).filter(VideoMetrics.publish_job_id == job.id).order_by(VideoMetrics.polled_at.desc()).first()
    if m is None or m.views is None:
        continue
    w.writerow([str(job.account_id), job.title or project.title, m.views, "", job.published_at.isoformat() if job.published_at else ""])
