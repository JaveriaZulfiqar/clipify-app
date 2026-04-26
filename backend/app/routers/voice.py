import os
import subprocess
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import edge_tts

router = APIRouter()

VOICE_MAP = {
    "formal":    {"male": "en-US-GuyNeural",    "female": "en-US-AriaNeural"},
    "casual":    {"male": "en-US-AndrewNeural", "female": "en-US-JennyNeural"},
    "energetic": {"male": "en-US-EricNeural",   "female": "en-US-MichelleNeural"},
}

SPEED_MAP = {"0.75": "-25%", "1": "+0%", "1.25": "+25%", "1.5": "+50%"}
PITCH_MAP = {"high": "+10Hz", "normal": "+0Hz", "low": "-10Hz"}

MUSIC_DIR  = Path(__file__).parent.parent / "music"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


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


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "voice"}


@router.get("/test")
def test_endpoint():
    return {"message": "Voice module is working", "available_voices": ["formal", "casual", "energetic"]}


@router.post("/generate")
async def generate_voice(data: VoiceRequest):
    # Step 1 — Validate
    if not data.script.strip():
        raise HTTPException(status_code=400, detail="Script cannot be empty")
    if not (0 <= data.music_volume <= 100):
        raise HTTPException(status_code=400, detail="Music volume must be between 0 and 100")

    try:
        # Step 2 — Resolve settings
        voice     = VOICE_MAP.get(data.tone, {}).get(data.gender, "en-US-JennyNeural")
        rate      = SPEED_MAP.get(data.speed, "+0%")
        pitch_val = PITCH_MAP.get(data.pitch, "+0Hz")

        # Step 3 — Generate voiceover with edge_tts
        raw_voice_path = str(OUTPUT_DIR / "raw_voice.mp3")
        communicate = edge_tts.Communicate(text=data.script, voice=voice, rate=rate, pitch=pitch_val)
        await communicate.save(raw_voice_path)

        # Step 4 — Normalize audio quality using ffmpeg (FE-4)
        normalized_path = str(OUTPUT_DIR / "normalized_voice.mp3")
        subprocess.run([
            "ffmpeg", "-y", "-i", raw_voice_path,
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            normalized_path
        ], check=True, capture_output=True)

        # Step 5 — Remove silences using ffmpeg (FE-6)
        silence_removed_path = str(OUTPUT_DIR / "silence_removed.mp3")
        subprocess.run([
            "ffmpeg", "-y", "-i", normalized_path,
            "-af", "silenceremove=stop_periods=-1:stop_duration=0.5:stop_threshold=-40dB",
            silence_removed_path
        ], check=True, capture_output=True)

        # Step 6 — Background music mixing using ffmpeg (FE-5, FE-7)
        if data.bg_music:
            music_file = MUSIC_DIR / f"{data.music_style}.mp3"
            if music_file.exists():
                mixed_path = str(OUTPUT_DIR / "mixed.mp3")
                music_vol = (data.music_volume / 100) * 0.5
                subprocess.run([
                    "ffmpeg", "-y",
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
            output_path = str(OUTPUT_DIR / "voiceover.wav")
            subprocess.run([
                "ffmpeg", "-y", "-i", final_voice_path, output_path
            ], check=True, capture_output=True)
            media_type = "audio/wav"
            filename   = "clipify-voiceover.wav"
        else:
            output_path = str(OUTPUT_DIR / "voiceover.mp3")
            subprocess.run([
                "ffmpeg", "-y", "-i", final_voice_path,
                "-b:a", "192k", output_path
            ], check=True, capture_output=True)
            media_type = "audio/mpeg"
            filename   = "clipify-voiceover.mp3"

        # Step 8 — Return file
        return FileResponse(output_path, media_type=media_type, filename=filename)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {str(e)}")
