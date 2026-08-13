import shutil
import subprocess
from pathlib import Path

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import PipelineJob, Artifact, ArtifactType, PipelineStage, PipelineStatus
from app.services import storage
from app.services.artifacts import save_artifact
from app.services.transcription import transcribe_words
from app.services.video_editing import plan_scenes, words_to_srt
from app.services.video_assembly import assemble_scenes
from app.services.visual_effects import build_visual_filter, build_caption_filter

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
        assemble_scenes(scenes, voice_path, raw_path)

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
