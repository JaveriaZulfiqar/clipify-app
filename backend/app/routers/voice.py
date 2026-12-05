import asyncio
import logging
import os
import re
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
from app.services import rate_limit
from app.database import get_db
from app.models import User, ArtifactType
from app.services import storage, consistency, delivery, tts_kokoro
from app.services.artifacts import get_owned_project, get_or_create_job, save_artifact

router = APIRouter()

VOICE_MAP = {
    "formal":    {"male": "en-US-GuyNeural",    "female": "en-US-AriaNeural"},
    # casual female: Ava (modern multilingual voice) rated 3.0/5 against 1.0 for Jenny in a blind test (one listener, 3 scripts)
    "casual":    {"male": "en-US-AndrewNeural", "female": "en-US-AvaMultilingualNeural"},
    "energetic": {"male": "en-US-EricNeural",   "female": "en-US-MichelleNeural"},
}

# Voices used by "expressive" delivery for English. These are Microsoft's newer "Multilingual" neural voices (Ava is tagged
# "Expressive", Andrew "Warm / Confident"); they take the same speed / pitch / volume controls. Non-English languages keep
# LANGUAGE_VOICE_MAP. Which of the two sets sounds better is a listening judgement: see scripts/voice_ab.py.
EXPRESSIVE_VOICES = {
    "formal":    {"male": "en-US-ChristopherNeural",       "female": "en-US-AriaNeural"},
    "casual":    {"male": "en-US-AndrewMultilingualNeural", "female": "en-US-AvaMultilingualNeural"},
    "energetic": {"male": "en-US-BrianMultilingualNeural",  "female": "en-US-EmmaMultilingualNeural"},
}

# Multi-language dubbing — edge-tts only ships one or two standard neural
# voices per non-English locale (no formal/casual/energetic personas the way
# en-US does above), so this maps language -> gender only. Voice IDs
# confirmed against a live `edge_tts.list_voices()` call, not guessed.
LANGUAGE_VOICE_MAP: dict[str, dict[str, str]] = {
    "es": {"male": "es-ES-AlvaroNeural",  "female": "es-ES-ElviraNeural"},
    "fr": {"male": "fr-FR-HenriNeural",   "female": "fr-FR-DeniseNeural"},
    "de": {"male": "de-DE-ConradNeural",  "female": "de-DE-KatjaNeural"},
    "hi": {"male": "hi-IN-MadhurNeural",  "female": "hi-IN-SwaraNeural"},
    "pt": {"male": "pt-BR-AntonioNeural", "female": "pt-BR-FranciscaNeural"},
    "ar": {"male": "ar-SA-HamedNeural",   "female": "ar-SA-ZariyahNeural"},
    "ja": {"male": "ja-JP-KeitaNeural",   "female": "ja-JP-NanamiNeural"},
    "ko": {"male": "ko-KR-InJoonNeural",  "female": "ko-KR-SunHiNeural"},
    "zh": {"male": "zh-CN-YunxiNeural",   "female": "zh-CN-XiaoxiaoNeural"},
    "ru": {"male": "ru-RU-DmitryNeural",  "female": "ru-RU-SvetlanaNeural"},
    "it": {"male": "it-IT-DiegoNeural",   "female": "it-IT-ElsaNeural"},
    "id": {"male": "id-ID-ArdiNeural",    "female": "id-ID-GadisNeural"},
    "tr": {"male": "tr-TR-AhmetNeural",   "female": "tr-TR-EmelNeural"},
    "ur": {"male": "ur-PK-AsadNeural",    "female": "ur-PK-UzmaNeural"},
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

log = logging.getLogger("uvicorn.error")

MUSIC_DIR = Path(__file__).parent.parent / "music"

# Every track is composed and synthesised by scripts/generate_music.py — no
# samples or recordings — so none of them can be claimed by Content ID.
MUSIC_STYLES = [
    {"key": "ambient", "label": "Ambient", "hint": "Calm, floating pads — explainers and relaxed topics"},
    {"key": "upbeat", "label": "Upbeat", "hint": "Driving 120 bpm beat — energetic tips and listicles"},
    {"key": "cinematic", "label": "Cinematic", "hint": "Deep, dramatic strings and low drums — storytelling"},
    {"key": "lofi", "label": "Lo-Fi", "hint": "Warm electric piano and a lazy beat — study and chill"},
    {"key": "inspiring", "label": "Inspiring", "hint": "Bright piano and a gentle build — motivation, success"},
    {"key": "suspense", "label": "Suspense", "hint": "Dark, tense and slow — mysteries and true crime"},
    {"key": "chill", "label": "Chill", "hint": "Soft, mellow groove — lifestyle and everyday topics"},
    {"key": "happy", "label": "Happy", "hint": "Bouncy and bright — fun facts and good news"},
    {"key": "corporate", "label": "Corporate", "hint": "Clean and confident — business and tech"},
]
MUSIC_KEYS = {m["key"] for m in MUSIC_STYLES}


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
    # Only meaningful for a "both"-platform project, where YouTube and
    # Facebook can each have their own voice/music/volume settings — tags the
    # saved artifact so the two stay independent version histories.
    platform:     str = "youtube"
    # Short code ("en", "es", "hi", …) — see LANGUAGE_VOICE_MAP. "en" (the
    # default) keeps today's tone-based VOICE_MAP behavior unchanged; any
    # other value picks that language's voice by gender instead of tone,
    # since edge-tts doesn't have distinct tone personas per locale.
    language:     str = "en"
    # "standard" (default): the original single-call delivery. "expressive": sentence-by-sentence delivery with its own
    # speed / pitch / loudness and chosen pauses (services/delivery.py) and modern voices. EXPERIMENTAL: in a blind listening
    # test (3 scripts, 1 listener) it was rated 1/5 against 3.3/5 for standard, so it is off by default.
    delivery:     str = "standard"
    # "edge" (default): Microsoft Edge-TTS. "kokoro": the open Kokoro-82M female voice, English only, run on the server CPU
    # (services/tts_kokoro.py). If Kokoro is not installed, or the language/gender is not covered, Edge-TTS is used instead and
    # the saved metadata says which engine really spoke.
    engine:       str = "edge"


def _clean_for_tts(text: str) -> str:
    """Strips what a speech engine can't say: emoji, markdown marks, and
    [stage directions]. Used on retries, after the original text failed."""
    text = re.sub(r"\[[^\]]{0,60}\]", " ", text)
    text = re.sub(r"[*_#`~>|]+", " ", text)
    text = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200d]", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


# Measured on the server: most requests for a 69 s narration finish in 1-2 s, but now and then the speech service streams a request at
# about real-time speed (66 s and 97 s for 69 s of speech; 29 s for 25 s). A slower request cannot be sped up, but the same text cut
# into a few pieces and requested at the same time finishes in about a quarter of the time. So: one request as before; if it has not
# finished after HEDGE_AFTER seconds, the script is also requested in parallel pieces, and whichever finishes first is kept. In the
# normal case the output is exactly what one request returns.
STALL_LIMIT = 15      # seconds of silence from the service before one request is given up on
HEDGE_AFTER = 6       # seconds before the parallel-pieces request is started alongside a slow one
PARALLEL_PIECES = 4
MIN_WORDS_TO_SPLIT = 30


def split_for_parallel(text: str, pieces: int = PARALLEL_PIECES) -> list[str]:
    """The text cut at sentence ends into at most `pieces` parts of similar length (by words). One part when it is short or has one sentence."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    words = len(text.split())
    if words < MIN_WORDS_TO_SPLIT or len(sentences) < 2:
        return [text.strip()]
    target = words / min(pieces, len(sentences))
    parts: list[str] = []
    cur: list[str] = []
    count = 0
    for sent in sentences:
        cur.append(sent)
        count += len(sent.split())
        if count >= target and len(parts) < pieces - 1:
            parts.append(" ".join(cur))
            cur, count = [], 0
    if cur:
        parts.append(" ".join(cur))
    return parts


def _join_audio(paths: list[str], out: str) -> None:
    """Joins the pieces into one mp3 (re-encoded, so the pieces need not match exactly)."""
    list_file = out + ".list.txt"
    with open(list_file, "w") as f:
        f.write("".join(f"file '{p}'\n" for p in paths))
    try:
        subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", list_file, "-c:a", "libmp3lame", "-b:a", "192k", out],
                       check=True, capture_output=True)
    finally:
        try:
            os.remove(list_file)
        except OSError:
            pass


async def _speak_once(text: str, voice: str, rate: str, pitch: str, volume: str, path: str) -> None:
    await edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch, volume=volume,
                               connect_timeout=8, receive_timeout=STALL_LIMIT).save(path)
    if not (os.path.exists(path) and os.path.getsize(path) > 1000):
        raise RuntimeError("the speech service returned no audio")


async def _speak_in_pieces(text: str, voice: str, rate: str, pitch: str, volume: str, path: str) -> None:
    parts = split_for_parallel(text)
    if len(parts) == 1:
        return await _speak_once(text, voice, rate, pitch, volume, path)
    piece_paths = [f"{path}.p{i}" for i in range(len(parts))]
    try:
        await asyncio.gather(*(_speak_once(t, voice, rate, pitch, volume, pp) for t, pp in zip(parts, piece_paths)))
        await asyncio.to_thread(_join_audio, piece_paths, path)
    finally:
        for pp in piece_paths:
            try:
                os.remove(pp)
            except OSError:
                pass


async def _synthesize(script: str, voice: str, rate: str, pitch: str, path: str, volume: str = "+0%") -> None:
    """edge-tts talks to a Microsoft service that sometimes drops a request (NoAudioReceived) or serves it slowly. Up to 3 rounds,
    cleaning the text from the second round on; inside a round a slow request is raced against the parallel-pieces version."""
    last: Exception | None = None
    for attempt in range(3):
        text = script if attempt == 0 else _clean_for_tts(script)
        paths = [f"{path}.r{attempt}a", f"{path}.r{attempt}b"]
        runs = [asyncio.create_task(_speak_once(text, voice, rate, pitch, volume, paths[0]))]
        try:
            done, _ = await asyncio.wait(runs, timeout=HEDGE_AFTER)
            if not done:
                log.warning("edge-tts: no finished audio after %ds, requesting it in parallel pieces as well", HEDGE_AFTER)
                runs.append(asyncio.create_task(_speak_in_pieces(text, voice, rate, pitch, volume, paths[1])))
            pending = set(runs)
            winner = None
            while pending and winner is None:
                done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for t in done:
                    if t.exception() is None:
                        winner = paths[runs.index(t)]
                        break
                    last = t.exception()
            if winner:
                os.replace(winner, path)
                return
        finally:
            for t in runs:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*runs, return_exceptions=True)
            for p in paths:
                try:
                    os.remove(p)
                except OSError:
                    pass
        log.warning("edge-tts attempt %d failed: %r", attempt + 1, last)
        await asyncio.sleep(1.0 * (attempt + 1))
    raise last or RuntimeError("speech generation failed")


async def _expressive_voice(text: str, voice: str, tone: str, rate: str, pitch: str, job_dir: Path) -> tuple[str, int]:
    """Speaks the script sentence by sentence with a planned delivery for each, then joins the clips with planned pauses."""
    segs = delivery.plan(text, tone)
    if not segs:
        raise ValueError("no sentences to speak")
    base_rate, base_pitch = delivery.parse_percent(rate), delivery.parse_percent(pitch)
    paths = [str(job_dir / f"seg_{i:03d}.mp3") for i in range(len(segs))]
    gate = asyncio.Semaphore(3)          # a few at a time: the speech service drops requests when hammered

    async def one(i: int, seg: "delivery.Segment") -> None:
        r, p, v = seg.prosody(base_rate, base_pitch)
        async with gate:
            await _synthesize(seg.text, voice, r, p, paths[i], v)

    await asyncio.gather(*(one(i, sg) for i, sg in enumerate(segs)))
    out = str(job_dir / "raw_voice.mp3")
    await asyncio.to_thread(delivery.join, paths, [sg.pause_after for sg in segs], out, FFMPEG)
    return out, len(segs)


@router.get("/music-styles")
def list_music_styles(user: User = Depends(get_current_user)):
    """Background-music choices whose track file is present on the server."""
    return [m for m in MUSIC_STYLES if (MUSIC_DIR / f"{m['key']}.mp3").exists()]


@router.get("/music-preview/{style}")
def music_preview(style: str, user: User = Depends(get_current_user)):
    if style not in MUSIC_KEYS or not (MUSIC_DIR / f"{style}.mp3").exists():
        raise HTTPException(status_code=404, detail="Unknown music style")
    return FileResponse(MUSIC_DIR / f"{style}.mp3", media_type="audio/mpeg")


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "voice"}


@router.get("/test")
def test_endpoint():
    return {"message": "Voice module is working", "available_voices": ["formal", "casual", "energetic"]}


@router.post("/generate", dependencies=[Depends(rate_limit.limit("voice", 20, 60))])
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
        expressive = data.delivery == "expressive"
        if data.language != "en" and data.language in LANGUAGE_VOICE_MAP:
            voice = LANGUAGE_VOICE_MAP[data.language].get(data.gender, LANGUAGE_VOICE_MAP[data.language]["female"])
        elif expressive and data.tone in EXPRESSIVE_VOICES:
            voice = EXPRESSIVE_VOICES[data.tone].get(data.gender, "en-US-AvaMultilingualNeural")
        else:
            voice = VOICE_MAP.get(data.tone, {}).get(data.gender, "en-US-JennyNeural")
        rate      = SPEED_MAP.get(data.speed, "+0%")
        pitch_val = PITCH_MAP.get(data.pitch, "+0Hz")

        # Step 3 — Generate voiceover with edge_tts
        # Pre-step: what is read aloud (and later shown as captions) is the script
        # with markdown, stage directions, emoji and links removed.
        spoken_text = consistency.speakable(data.script) or data.script
        if data.language == "en":
            spoken_text = consistency.remove_fillers(spoken_text) or spoken_text   # no "um" / "uh" in the narration or the captions
        raw_voice_path = str(job_dir / "raw_voice.mp3")
        delivery_used, segments_spoken = "standard", 1
        if expressive:
            try:
                raw_voice_path, segments_spoken = await _expressive_voice(spoken_text, voice, data.tone, rate, pitch_val, job_dir)
                delivery_used = "expressive"
            except Exception as e:  # noqa: BLE001 — never lose the voiceover over a delivery nicety
                log.warning("expressive delivery failed, using standard delivery: %r", e)
                if data.language == "en":
                    voice = VOICE_MAP.get(data.tone, {}).get(data.gender, "en-US-JennyNeural")
        engine_used = "edge"
        if delivery_used == "standard" and data.engine == "kokoro" and data.language == "en" and data.gender == "female" and tts_kokoro.available():
            try:
                kokoro_path = str(job_dir / "raw_voice.wav")
                await asyncio.to_thread(tts_kokoro.synthesize, spoken_text, kokoro_path, tts_kokoro.speed_from_setting(data.speed))
                raw_voice_path, engine_used, voice = kokoro_path, "kokoro", tts_kokoro.VOICE
            except Exception as e:  # noqa: BLE001 — never lose the voiceover over an engine preference
                log.warning("kokoro failed, using edge-tts: %r", e)
        if delivery_used == "standard" and engine_used == "edge":
            await _synthesize(spoken_text, voice, rate, pitch_val, raw_voice_path)

        # Step 4 — Normalize audio quality using ffmpeg (FE-4)
        normalized_path = str(job_dir / "normalized_voice.mp3")
        subprocess.run([
            FFMPEG, "-y", "-i", raw_voice_path,
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            normalized_path
        ], check=True, capture_output=True)

        # Step 5 — Shorten long silences using ffmpeg (FE-6). Expressive delivery has its own planned pauses, so it skips
        # this step. A long silence is cut down to 0.3 s instead of being deleted outright: in a blind test the same voice scored
        # 3.3/5 with the pauses kept against 1.3/5 with them deleted (one listener, 3 scripts).
        silence_removed_path = str(job_dir / "silence_removed.mp3")
        if delivery_used == "expressive":
            silence_removed_path = normalized_path
        else:
            subprocess.run([
                FFMPEG, "-y", "-i", normalized_path,
                "-af", "silenceremove=stop_periods=-1:stop_duration=0.5:stop_silence=0.3:stop_threshold=-40dB",
                silence_removed_path
            ], check=True, capture_output=True)

        # Step 6 — Background music mixing using ffmpeg (FE-5, FE-7)
        if data.bg_music:
            music_file = MUSIC_DIR / f"{data.music_style}.mp3"
            if data.music_style in MUSIC_KEYS and music_file.exists():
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

        # Post-step: natural speech is about 2-3 words a second; far outside that
        # the audio is probably cut off or full of gaps. Recorded, never blocking.
        voice_seconds = consistency.probe_duration(output_path)
        pace_warning = consistency.speech_pace_warning(len(spoken_text.split()), voice_seconds)
        if pace_warning:
            log.warning("voice check: %s", pace_warning)

        # Step 8 — Persist the final artifact to object storage (S3/MinIO).
        clean_voice_url = None
        # Phase 1 wires this storage_url into an Artifact row for version
        # history; for now we just make sure nothing lives only on local disk.
        try:
            storage.ensure_bucket()
            storage_key = f"voice/{user.id}/{job_id}/{filename}"
            storage_url = storage.upload_file(output_path, storage_key, content_type=media_type)
            # The same voice WITHOUT the music: captions and scene cuts are timed from it at assembly. Speech recognition hears
            # word starts and ends later and less exactly under music, which made the captions trail the voice.
            if final_voice_path != silence_removed_path:
                clean_voice_url = storage.upload_file(silence_removed_path, f"voice/{user.id}/{job_id}/clean_voice.mp3",
                                                      content_type="audio/mpeg")
        except Exception:
            # Object storage being unreachable shouldn't block returning audio
            # the user is actively waiting on — log and continue.
            storage_url = None

        if pipeline_job is not None and storage_url:
            save_artifact(db, pipeline_job, "voice", ArtifactType.voice, storage_url, metadata={
                "tone": data.tone, "gender": data.gender, "speed": data.speed,
                "pitch": data.pitch, "format": data.format, "bg_music": data.bg_music,
                "music_style": data.music_style, "music_volume": data.music_volume,
                "platform": data.platform, "language": data.language,
                # The exact text that was spoken: assembly uses it to correct
                # words Whisper mis-hears when it builds captions and scenes.
                "script_text": spoken_text[:20000],
                "seconds": round(voice_seconds, 2) if voice_seconds else None,
                "pace_warning": pace_warning,
                "delivery": delivery_used, "voice": voice, "engine": engine_used, "segments": segments_spoken,
                "clean_voice_url": clean_voice_url,
            }, platform=data.platform)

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
        log.error("voice generation: ffmpeg failed: %s", e.stderr.decode(errors="ignore")[-800:])
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {e.stderr.decode(errors='ignore')}")
    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        log.exception("voice generation failed (script %d chars, voice settings %s/%s)", len(data.script), data.tone, data.gender)
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {str(e)}")
