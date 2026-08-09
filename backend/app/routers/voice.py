import os
import shutil
import subprocess
import uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
import edge_tts

from app.dependencies import get_current_user
from app.database import get_db
from app.models import User, ArtifactType
from app.services import storage
from app.services.artifacts import get_owned_project, get_or_create_job, save_artifact

router = APIRouter()

VOICE_MAP = {
    "formal":    {"male": "en-US-GuyNeural",    "female": "en-US-AriaNeural"},
    "casual":    {"male": "en-US-AndrewNeural", "female": "en-US-JennyNeural"},
    "energetic": {"male": "en-US-EricNeural",   "female": "en-US-MichelleNeural"},
}

SPEED_MAP = {"0.75": "-25%", "1": "+0%", "1.25": "+25%", "1.5": "+50%"}
PITCH_MAP = {"high": "+10Hz", "normal": "+0Hz", "low": "-10Hz"}

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

# Local scratch space for ffmpeg's file-based processing — per-request subdirectory
# so concurrent requests never collide (previously all requests shared fixed
# filenames in one outputs/ dir). This is intermediate/working storage only; the
# final artifact is uploaded to object storage (see storage.py) before the
# response is returned, and the whole per-request directory is deleted after.
OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

MUSIC_DIR = Path(__file__).parent.parent / "music"


class VoiceRequest(BaseModel):
    script:       str
    tone:         str = "casual"
    speed:        str = "1"
    gender:       str = "female"
    pitch:        str = "normal"
    format:       str = "mp3"
    bg_music:     bool = False
    music_style:  str = "ambient"
    music_volume: int = 30
    project_id:   str | None = None


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "voice"}


@router.get("/test")
def test_endpoint():
    return {"message": "Voice module is working", "available_voices": ["formal", "casual", "energetic"]}


@router.post("/generate")
async def generate_voice(
    data: VoiceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Step 1 — Validate
    if not data.script.strip():
        raise HTTPException(status_code=400, detail="Script cannot be empty")
    if not (0 <= data.music_volume <= 100):
        raise HTTPException(status_code=400, detail="Music volume must be between 0 and 100")

    pipeline_job = None
    if data.project_id:
        try:
            project_uuid = uuid.UUID(data.project_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid project_id")
        project = get_owned_project(db, project_uuid, user)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        pipeline_job = get_or_create_job(db, project)

    job_id = str(uuid.uuid4())
    job_dir = OUTPUT_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    try:
        # Step 2 — Resolve settings
        voice     = VOICE_MAP.get(data.tone, {}).get(data.gender, "en-US-JennyNeural")
        rate      = SPEED_MAP.get(data.speed, "+0%")
        pitch_val = PITCH_MAP.get(data.pitch, "+0Hz")

        # Step 3 — Generate voiceover with edge_tts
        raw_voice_path = str(job_dir / "raw_voice.mp3")
        communicate = edge_tts.Communicate(text=data.script, voice=voice, rate=rate, pitch=pitch_val)
        await communicate.save(raw_voice_path)

        # Step 4 — Normalize audio quality using ffmpeg (FE-4)
        normalized_path = str(job_dir / "normalized_voice.mp3")
        subprocess.run([
            FFMPEG, "-y", "-i", raw_voice_path,
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            normalized_path
        ], check=True, capture_output=True)

        # Step 5 — Remove silences using ffmpeg (FE-6)
        silence_removed_path = str(job_dir / "silence_removed.mp3")
        subprocess.run([
            FFMPEG, "-y", "-i", normalized_path,
            "-af", "silenceremove=stop_periods=-1:stop_duration=0.5:stop_threshold=-40dB",
            silence_removed_path
        ], check=True, capture_output=True)

        # Step 6 — Background music mixing using ffmpeg (FE-5, FE-7)
        if data.bg_music:
            music_file = MUSIC_DIR / f"{data.music_style}.mp3"
            if music_file.exists():
                mixed_path = str(job_dir / "mixed.mp3")
                music_vol = (data.music_volume / 100) * 0.5
                subprocess.run([
                    FFMPEG, "-y",
                    "-i", silence_removed_path,
                    "-stream_loop", "-1", "-i", str(music_file),
                    "-filter_complex",
                    f"[1:a]volume={music_vol}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[out]",
                    "-map", "[out]",
                    "-shortest",
                    mixed_path
                ], check=True, capture_output=True)
                final_voice_path = mixed_path
            else:
                final_voice_path = silence_removed_path
        else:
            final_voice_path = silence_removed_path

        # Step 7 — Export in requested format
        if data.format == "wav":
            output_path = str(job_dir / "voiceover.wav")
            subprocess.run([
                FFMPEG, "-y", "-i", final_voice_path, output_path
            ], check=True, capture_output=True)
            media_type = "audio/wav"
            filename   = "clipify-voiceover.wav"
        else:
            output_path = str(job_dir / "voiceover.mp3")
            subprocess.run([
                FFMPEG, "-y", "-i", final_voice_path,
                "-b:a", "192k", output_path
            ], check=True, capture_output=True)
            media_type = "audio/mpeg"
            filename   = "clipify-voiceover.mp3"

        # Step 8 — Persist the final artifact to object storage (S3/MinIO).
        # Phase 1 wires this storage_url into an Artifact row for version
        # history; for now we just make sure nothing lives only on local disk.
        try:
            storage.ensure_bucket()
            storage_key = f"voice/{user.id}/{job_id}/{filename}"
            storage_url = storage.upload_file(output_path, storage_key, content_type=media_type)
        except Exception:
            # Object storage being unreachable shouldn't block returning audio
            # the user is actively waiting on — log and continue.
            storage_url = None

        if pipeline_job is not None and storage_url:
            save_artifact(db, pipeline_job, "voice", ArtifactType.voice, storage_url, metadata={
                "tone": data.tone, "gender": data.gender, "speed": data.speed,
                "pitch": data.pitch, "format": data.format, "bg_music": data.bg_music,
            })

        # Step 9 — Return file, then clean up the per-job scratch directory
        # once it's been streamed to the client (the durable copy is in
        # object storage from Step 8).
        response = FileResponse(
            output_path,
            media_type=media_type,
            filename=filename,
            background=BackgroundTask(shutil.rmtree, job_dir, ignore_errors=True),
        )
        if storage_url:
            response.headers["X-Artifact-Storage-Url"] = storage_url
        return response

    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    except subprocess.CalledProcessError as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {e.stderr.decode(errors='ignore')}")
    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {str(e)}")
