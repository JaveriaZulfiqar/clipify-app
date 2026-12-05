import asyncio
import io
import os
import subprocess
import tempfile

from fastapi import APIRouter, File, Form, HTTPException, Depends, UploadFile
from pydantic import BaseModel
import httpx
from bs4 import BeautifulSoup
from PIL import Image
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.services import rate_limit
from app.models import Account, User
from app.services import article_extract, creator_style, topic_safety, url_safety
from app.services.token_refresh import get_valid_google_access_token

router = APIRouter()


class TextInputRequest(BaseModel):
    topic: str
    platform: str
    tone: str
    speed: str


class URLInputRequest(BaseModel):
    url: str
    platform: str
    tone: str
    speed: str


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "input"}


@router.get("/test")
def test_endpoint():
    return {"message": "Input module is working"}


@router.post("/submit-text")
async def submit_text(request: TextInputRequest, user: User = Depends(get_current_user)):
    if not request.topic.strip():
        raise HTTPException(status_code=400, detail="Topic cannot be empty")

    # Safety gate before the topic goes to the script engine (services/topic_safety.py).
    verdict = await topic_safety.assess(request.topic)
    if verdict.level == "block":
        raise HTTPException(status_code=422, detail=verdict.message())

    return {
        "safety_level": verdict.level,
        "safety_notice": (verdict.reason or f"This topic touches {verdict.category.replace('_', ' ') or 'a sensitive area'}.") if verdict.level == "sensitive" else "",
        "status": "success",
        "source": "text",
        "content": request.topic,
        "platform": request.platform,
        "tone": request.tone,
        "speed": request.speed
    }


@router.post("/submit-url", dependencies=[Depends(rate_limit.limit("urlfetch", 30, 60))])
async def submit_url(request: URLInputRequest, user: User = Depends(get_current_user)):
    if not request.url.strip():
        raise HTTPException(status_code=400, detail="URL cannot be empty")
    
    try:
        # Public addresses only — see services/url_safety.py (SSRF guard).
        html = await url_safety.fetch_public_text(request.url)
        # The article itself, without the site's menus and footers, turned into a short brief (services/article_extract.py).
        title, body = article_extract.extract(html)
        if len(body) < 80:
            raise ValueError("no readable article text on that page")
        content = await article_extract.brief(title, body)
        
        return {
            "status": "success",
            "source": "url",
            "content": content,
            "title": content.split("\n", 1)[0][:120],
            "platform": request.platform,
            "tone": request.tone,
            "speed": request.speed
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not fetch URL: {str(e)}")


# ---------------------------------------------------------------- style references

class CreatorRequest(BaseModel):
    url: str
    # Optional: the spoken words of one of their videos, pasted by the user.
    # YouTube blocks automatic transcript reads from servers like ours, so
    # this is the reliable way to get word-level style matching.
    transcript_text: str = ""


@router.post("/reference/creator", dependencies=[Depends(rate_limit.limit("reference", 10, 60))])
async def reference_creator(data: CreatorRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Finds a YouTube creator's three most-viewed videos and describes their
    style (hooks, structure, tone, pacing) so the script can be written the
    same way — in new words."""
    key = os.getenv("YOUTUBE_API_KEY")
    token = None
    account = db.query(Account).filter(Account.user_id == user.id, Account.platform == "youtube").first()
    if account is not None:
        try:
            token = await get_valid_google_access_token(db, account)
        except Exception:
            token = None
    pasted = data.transcript_text.strip()[:8000]
    try:
        if not token and not key and pasted:
            # No YouTube connection to look the channel up with — the pasted
            # transcript alone is enough to describe how the creator writes.
            try:
                _, handle = creator_style._channel_ref(data.url)
            except creator_style.CreatorError:
                handle = ""
            channel = {"id": "", "title": handle or "Pasted transcript", "handle": handle, "subscribers": None, "videos": 0}
            videos, transcripts = [], {}
            profile = await creator_style.build_profile(f"Channel: {channel['title']}\n\n--- Transcript pasted by the user:\n{pasted}")
        else:
            channel, videos = await creator_style.top_videos(data.url, token, key)
            texts = await asyncio.gather(*(creator_style.transcript(v["id"]) for v in videos))
            transcripts = {v["id"]: t for v, t in zip(videos, texts)}
            material = creator_style.material_from_videos(channel, videos, transcripts)
            if pasted:
                material += f"\n\n--- Transcript pasted by the user (one of this creator's videos):\n{pasted}"
            profile = await creator_style.build_profile(material)
    except creator_style.CreatorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not analyse that channel: {str(e)[:120]}")
    record = {
        "kind": "creator", "label": f"{channel['title']} (top {len(videos)} videos)" if videos else f"{channel['title']} (pasted transcript)", "channel": channel,
        "videos": videos, "profile": profile, "notes": "",
        "sources": [t for t in transcripts.values() if t] + ([pasted] if pasted else []),
    }
    ref_id = creator_style.save_reference(user.id, record)
    return {
        "reference_id": ref_id, "label": record["label"], "channel": channel, "profile": profile,
        "videos": [{**v, "words_read": bool(transcripts.get(v["id"]))} for v in videos],
        "words_read": sum(1 for t in transcripts.values() if t) + (1 if pasted else 0),
    }


MAX_REFERENCE_BYTES = 200 * 1024 * 1024


def _palette(img: Image.Image, k: int = 5) -> list[str]:
    small = img.convert("RGB").resize((120, 120))
    q = small.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: k * 3]
    return ["#%02x%02x%02x" % tuple(pal[i:i + 3]) for i in range(0, len(pal), 3)]


async def _groq_transcribe(path: str) -> str:
    key = os.getenv("GROQ_API_KEY", "")
    async with httpx.AsyncClient(timeout=120) as client:
        with open(path, "rb") as f:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={"model": "whisper-large-v3-turbo", "response_format": "text"},
                files={"file": ("audio.mp3", f, "audio/mpeg")},
            )
        resp.raise_for_status()
    return resp.text.strip()


@router.post("/reference/media", dependencies=[Depends(rate_limit.limit("reference", 10, 60))])
async def reference_media(
    file: UploadFile = File(...), note: str = Form(""), user: User = Depends(get_current_user),
):
    """The user's own reference video or image. A video's speech is
    transcribed and profiled like a creator's; an image contributes its colour
    palette and the user's note."""
    raw = await file.read(MAX_REFERENCE_BYTES + 1)
    if len(raw) > MAX_REFERENCE_BYTES:
        raise HTTPException(status_code=413, detail="That file is over 200 MB — trim it first")
    ctype = (file.content_type or "").lower()
    note = note.strip()[:600]
    if ctype.startswith("image/"):
        try:
            img = Image.open(io.BytesIO(raw))
            colours = _palette(img)
        except Exception:
            raise HTTPException(status_code=400, detail="That file isn't a picture we can read")
        record = {"kind": "image", "label": f"Your reference image ({file.filename or 'image'})", "profile": {}, "notes":
                  (note + " " if note else "") + f"Main colours of the reference picture: {', '.join(colours)}.", "sources": []}
        ref_id = creator_style.save_reference(user.id, record)
        return {"reference_id": ref_id, "kind": "image", "label": record["label"], "colours": colours, "profile": None, "transcript_words": 0}

    with tempfile.TemporaryDirectory(prefix="clipify_ref_") as tmp:
        src, audio = os.path.join(tmp, "in"), os.path.join(tmp, "a.mp3")
        with open(src, "wb") as f:
            f.write(raw)
        proc = await asyncio.to_thread(
            subprocess.run,
            ["ffmpeg", "-y", "-v", "error", "-i", src, "-t", "300", "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", audio],
            capture_output=True,
        )
        if proc.returncode != 0 or not os.path.exists(audio):
            raise HTTPException(status_code=400, detail="That file isn't a video or picture we can read")
        try:
            text = await _groq_transcribe(audio)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"Couldn't transcribe the video just now: {str(e)[:100]}")
    if len(text.split()) < 15:
        raise HTTPException(status_code=400, detail="We couldn't hear enough speech in that video to learn its style.")
    try:
        profile = await creator_style.build_profile(f"Reference video spoken words:\n{text[:8000]}")
    except creator_style.CreatorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    record = {"kind": "video", "label": f"Your reference video ({file.filename or 'video'})", "profile": profile, "notes": note, "sources": [text]}
    ref_id = creator_style.save_reference(user.id, record)
    return {"reference_id": ref_id, "kind": "video", "label": record["label"], "profile": profile, "transcript_words": len(text.split())}
