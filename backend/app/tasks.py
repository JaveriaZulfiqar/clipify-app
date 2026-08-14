import asyncio
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import PipelineJob, Artifact, ArtifactType, PipelineStage, PipelineStatus, PublishJob, PublishStatus, Account
from app.services import storage
from app.services.artifacts import save_artifact
from app.services.transcription import transcribe_words
from app.services.video_editing import plan_scenes, words_to_srt
from app.services.video_assembly import assemble_scenes
from app.services.visual_effects import build_visual_filter, build_caption_filter, build_watermark_filter, EXPORT_ASPECT_FILTERS
from app.services.token_refresh import get_valid_google_access_token
from app.services.youtube_publish import upload_video
from app.services.facebook_publish import upload_reel
from app.services.analytics import pull_youtube_stats, pull_facebook_stats

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"


@celery_app.task(name="app.tasks.ping")
def ping() -> str:
    """Infra smoke-test task — confirms the worker is consuming from Redis correctly."""
    return "pong"


@celery_app.task(name="app.tasks.assemble_video", bind=True)
def assemble_video(
    self,
    job_id: str,
    style: str = "storytelling",
    platform: str = "youtube",
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    zoom: bool = True,
):
    """Faceless-reel assembly (Module 5+6+7 merged): transcribe the project's
    latest voiceover, plan scene cuts from the pacing rules for `style`,
    composite scenes in MoviePy, then a single FFmpeg pass for aspect ratio,
    zoom, color grading, and caption burn-in. Runs on a Celery worker — see
    the Phase 2 load test in the plan for why this can never be inline in a
    request handler (multi-minute even for short clips on CPU-only infra).
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/video_jobs/{job_id}")
    try:
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job is None:
            raise ValueError(f"PipelineJob {job_id} not found")

        job.status = PipelineStatus.running
        job.current_stage = PipelineStage.assembly
        db.commit()

        voice_artifact = (
            db.query(Artifact)
            .filter(Artifact.job_id == job.id, Artifact.type == ArtifactType.voice)
            .order_by(Artifact.version_number.desc())
            .first()
        )
        if voice_artifact is None:
            raise ValueError("No voiceover found for this project — generate one before assembling video")

        work_dir.mkdir(parents=True, exist_ok=True)
        voice_path = str(work_dir / "voice.mp3")
        storage.download_to_path(storage.key_from_storage_url(voice_artifact.storage_url), voice_path)

        words = transcribe_words(voice_path)
        if not words:
            raise ValueError("Transcription produced no words — voiceover may be silent or unreadable")
        scenes = plan_scenes(words, style)

        raw_path = str(work_dir / "raw.mp4")
        assemble_scenes(scenes, voice_path, raw_path, work_dir=str(work_dir))

        srt_path = str(work_dir / "captions.srt")
        Path(srt_path).write_text(words_to_srt(words))

        final_path = str(work_dir / "final.mp4")
        vf = f"{build_visual_filter(platform, brightness, contrast, saturation, zoom)},{build_caption_filter(srt_path)}"
        subprocess.run(
            [FFMPEG, "-y", "-i", raw_path, "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", final_path],
            check=True, capture_output=True,
        )

        storage.ensure_bucket()
        key = f"video/{job.project_id}/{job_id}/final.mp4"
        storage_url = storage.upload_file(final_path, key, content_type="video/mp4")

        save_artifact(db, job, "assembly", ArtifactType.video, storage_url, metadata={
            "style": style, "platform": platform, "scene_count": len(scenes), "word_count": len(words),
            "brightness": brightness, "contrast": contrast, "saturation": saturation, "zoom": zoom,
        })
        # save_artifact() defaults job.status to "running" (it's a generic
        # per-stage helper) — this task is the terminal step of the merged
        # 5+6+7 pipeline, so the job is actually done once this succeeds.
        job.current_stage = PipelineStage.done
        job.status = PipelineStatus.complete
        db.commit()
        return {"status": "complete", "storage_url": storage_url}

    except subprocess.CalledProcessError as e:
        db.rollback()
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job:
            job.status = PipelineStatus.failed
            db.commit()
        raise RuntimeError(f"ffmpeg failed: {e.stderr.decode(errors='ignore')}") from e
    except Exception:
        db.rollback()
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job:
            job.status = PipelineStatus.failed
            db.commit()
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.export_video_variant", bind=True)
def export_video_variant(self, artifact_id: str, aspect_ratio: str):
    """Re-crops an already-assembled video into a cross-posting aspect ratio
    (square, landscape) — a single ffmpeg pass on an existing short clip, not
    a full re-assembly (no re-transcription, no MoviePy composition), but
    still routed through Celery rather than inline since any video encode on
    this CPU-only infra is exactly the kind of thing the Phase 2 load test
    said never belongs in a request handler.
    Polled via Celery's own AsyncResult (see export.py) rather than a new DB
    table — this doesn't advance a PipelineJob's stage, it's a side artifact.
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/export_jobs/{self.request.id}")
    try:
        if aspect_ratio not in EXPORT_ASPECT_FILTERS:
            raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")

        artifact = db.query(Artifact).filter(Artifact.id == artifact_id).first()
        if artifact is None:
            raise ValueError(f"Artifact {artifact_id} not found")
        job = db.query(PipelineJob).filter(PipelineJob.id == artifact.job_id).first()

        work_dir.mkdir(parents=True, exist_ok=True)
        source_path = str(work_dir / "source.mp4")
        storage.download_to_path(storage.key_from_storage_url(artifact.storage_url), source_path)

        output_path = str(work_dir / "export.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-i", source_path, "-vf", EXPORT_ASPECT_FILTERS[aspect_ratio],
             "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", output_path],
            check=True, capture_output=True,
        )

        storage.ensure_bucket()
        key = f"export/{job.project_id}/{artifact.id}/{aspect_ratio.replace(':', 'x')}.mp4"
        storage_url = storage.upload_file(output_path, key, content_type="video/mp4")

        export_artifact = save_artifact(db, job, "export", ArtifactType.video, storage_url, metadata={
            "aspect_ratio": aspect_ratio, "source_artifact_id": str(artifact.id),
        })
        return {"status": "complete", "storage_url": storage_url, "artifact_id": str(export_artifact.id)}

    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffmpeg failed: {e.stderr.decode(errors='ignore')}") from e
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.publish_video", bind=True)
def publish_video(self, publish_job_id: str):
    """Uploads a finished video artifact to YouTube or Facebook. Runs on a
    Celery worker for the same reason video assembly does — a video upload
    over the account's actual connection speed is not something to hold a
    request handler open for.
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/publish_jobs/{publish_job_id}")
    try:
        job = db.query(PublishJob).filter(PublishJob.id == publish_job_id).first()
        if job is None:
            raise ValueError(f"PublishJob {publish_job_id} not found")

        job.status = PublishStatus.uploading
        db.commit()

        artifact = db.query(Artifact).filter(Artifact.id == job.artifact_id).first()
        account = db.query(Account).filter(Account.id == job.account_id).first()
        if artifact is None or account is None:
            raise ValueError("Artifact or Account for this publish job no longer exists")

        work_dir.mkdir(parents=True, exist_ok=True)
        source_path = str(work_dir / "source.mp4")
        storage.download_to_path(storage.key_from_storage_url(artifact.storage_url), source_path)

        if job.watermark:
            watermarked_path = str(work_dir / "watermarked.mp4")
            subprocess.run(
                [FFMPEG, "-y", "-i", source_path, "-vf", build_watermark_filter(),
                 "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", watermarked_path],
                check=True, capture_output=True,
            )
            upload_path = watermarked_path
        else:
            upload_path = source_path

        title = job.title or "Untitled"
        description = job.description or ""

        if job.platform == "youtube":
            access_token = asyncio.run(get_valid_google_access_token(db, account))
            result = upload_video(access_token, upload_path, title, description)
        elif job.platform == "facebook":
            result = asyncio.run(upload_reel(account.external_page_id, account.access_token, upload_path, description))
        else:
            raise ValueError(f"Unsupported publish platform: {job.platform}")

        job.status = PublishStatus.published
        job.external_video_id = result["video_id"]
        job.external_url = result["url"]
        job.published_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "published", "url": result["url"]}

    except Exception as e:
        db.rollback()
        job = db.query(PublishJob).filter(PublishJob.id == publish_job_id).first()
        if job:
            job.status = PublishStatus.failed
            job.error_message = str(e)[:2000]
            db.commit()
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.poll_all_published_videos")
def poll_all_published_videos():
    """Celery Beat hourly job (Phase 5) — pulls fresh view/engagement stats
    for every published video and appends a VideoMetrics snapshot, so the
    analytics dashboard can chart trends over time rather than a single
    current number. One video's API failure (revoked token, deleted video)
    doesn't stop the rest of the batch.
    """
    from app.models import VideoMetrics

    db = SessionLocal()
    polled, failed = 0, 0
    try:
        jobs = db.query(PublishJob).filter(PublishJob.status == PublishStatus.published).all()
        for job in jobs:
            try:
                account = db.query(Account).filter(Account.id == job.account_id).first()
                if account is None or not job.external_video_id:
                    continue

                if job.platform == "youtube":
                    access_token = asyncio.run(get_valid_google_access_token(db, account))
                    stats = asyncio.run(pull_youtube_stats(access_token, job.external_video_id))
                elif job.platform == "facebook":
                    stats = asyncio.run(pull_facebook_stats(job.external_video_id, account.access_token))
                else:
                    continue

                db.add(VideoMetrics(
                    publish_job_id=job.id,
                    views=stats.get("views"), likes=stats.get("likes"),
                    comments=stats.get("comments"), shares=stats.get("shares"),
                    watch_time_seconds=stats.get("watch_time_seconds"),
                ))
                db.commit()
                polled += 1
            except Exception:
                db.rollback()
                failed += 1
        return {"polled": polled, "failed": failed}
    finally:
        db.close()
