from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import subprocess
import edge_tts

router = APIRouter()

VOICE_MAP = {
    "formal":    {"male": "en-US-GuyNeural",    "female": "en-US-AriaNeural"},
    "casual":    {"male": "en-US-AndrewNeural", "female": "en-US-JennyNeural"},
    "energetic": {"male": "en-US-EricNeural",   "female": "en-US-MichelleNeural"},
}

SPEED_MAP = {
    "0.75": "-25%",
    "1":    "+0%",
    "1.25": "+25%",
    "1.5":  "+50%",
}


class VoiceRequest(BaseModel):
    script: str
    tone: str
    speed: str
    gender: str = "female"
    format: str = "mp3"


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "voice"}


@router.get("/test")
def test_endpoint():
    return {"message": "Voice module is working", "available_voices": ["formal", "casual", "energetic"]}


@router.post("/generate")
async def generate_voice(request: VoiceRequest):
    if not request.script.strip():
        raise HTTPException(status_code=400, detail="Script cannot be empty")

    try:
        voice = VOICE_MAP.get(request.tone, {}).get(request.gender, "en-US-JennyNeural")
        rate = SPEED_MAP.get(request.speed, "+0%")

        communicate = edge_tts.Communicate(text=request.script, voice=voice, rate=rate)
        await communicate.save("clipify_voice_output.mp3")

        if request.format == "wav":
            subprocess.run(
                ["ffmpeg", "-y", "-i", "clipify_voice_output.mp3", "clipify_voice_output.wav"],
                check=True
            )
            output_file = "clipify_voice_output.wav"
            media_type = "audio/wav"
            filename = "voiceover.wav"
        else:
            output_file = "clipify_voice_output.mp3"
            media_type = "audio/mpeg"
            filename = "voiceover.mp3"

        return FileResponse(output_file, media_type=media_type, filename=filename)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {str(e)}")
