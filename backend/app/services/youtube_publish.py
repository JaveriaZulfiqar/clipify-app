"""YouTube video upload via the official google-api-python-client —
deliberately not raw httpx here (unlike Groq/Facebook/Replicate elsewhere in
this codebase): the resumable upload protocol (chunked, resumable session
URIs, retry-on-5xx) is exactly the kind of thing not worth hand-rolling.
"""
import io

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload
from google.oauth2.credentials import Credentials


def upload_video(
    access_token: str,
    video_path: str,
    title: str,
    description: str,
    tags: list[str] | None = None,
    privacy_status: str = "unlisted",
    contains_synthetic_media: bool = False,
) -> dict:
    """Uploads a local video file to the authenticated user's YouTube channel.
    `privacy_status` defaults to "unlisted" — deliberately not "public" by
    default, since this is the first real upload path and a caller can
    always request "public" explicitly once they trust it.
    Returns {"video_id": ..., "url": ...} on success.
    """
    creds = Credentials(token=access_token)
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags or [],
            "categoryId": "22",  # People & Blogs — reasonable default for short-form content
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
            # YouTube's "altered or synthetic content" disclosure — set when
            # the video has an AI presenter or AI-generated scenes.
            "containsSyntheticMedia": contains_synthetic_media,
        },
    }

    media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()

    video_id = response["id"]
    return {"video_id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}"}


THUMBNAIL_PREFIX = "Video published, but thumbnail could not be attached: "


def explain_thumbnail_error(err: Exception) -> str:
    """Turns YouTube's thumbnails.set failure into something a person can act
    on. The usual cause of this 403 is not a bug: YouTube only allows custom
    thumbnails on channels verified with a phone number."""
    text = str(err)
    low = text.lower()
    if "custom video thumbnails" in low or "youtubesignuprequired" in low or ("403" in low and "forbidden" in low):
        return (
            THUMBNAIL_PREFIX + "YouTube only allows custom thumbnails on a phone-verified channel. "
            "Verify this channel at https://www.youtube.com/verify (it can take up to a day to switch on), "
            "then press \"Retry thumbnail\" here — the video doesn't need to be published again."
        )
    if "uploadsizelimit" in low or "invalidimage" in low or "mediabodyrequired" in low:
        return THUMBNAIL_PREFIX + "the image was rejected (too large or not a valid JPG/PNG). Pick a different thumbnail and press \"Retry thumbnail\"."
    if "insufficient" in low or "401" in low or "invalid_grant" in low:
        return THUMBNAIL_PREFIX + "this account's YouTube permission is out of date. Reconnect the account in Accounts, then press \"Retry thumbnail\"."
    return THUMBNAIL_PREFIX + text[:600]


MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024 - 64 * 1024   # YouTube's limit for thumbnails.set is 2 MB; stay a little under it


def prepare_thumbnail(image_bytes: bytes) -> tuple[bytes, str]:
    """Turns whatever the generator produced into something thumbnails.set will accept: an RGB JPEG under 2 MB.
    A 16:9 image bigger than 1280x720 is scaled down to 1280x720 (YouTube's recommended size); other shapes keep their
    proportions. PNG photos easily exceed 2 MB and the API rejects them, which looked like "thumbnail not attached"."""
    from PIL import Image

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    if abs(w / h - 16 / 9) < 0.03 and w > 1280:
        img = img.resize((1280, 720), Image.LANCZOS)
    quality, scale = 92, 1.0
    for _ in range(12):
        work = img if scale == 1.0 else img.resize((max(2, int(img.width * scale)), max(2, int(img.height * scale))), Image.LANCZOS)
        buf = io.BytesIO()
        work.save(buf, "JPEG", quality=quality, optimize=True)
        if buf.tell() <= MAX_THUMBNAIL_BYTES:
            return buf.getvalue(), "image/jpeg"
        if quality > 72:
            quality -= 8
        else:
            scale *= 0.85
    return buf.getvalue(), "image/jpeg"


def channel_thumbnail_status(access_token: str) -> dict:
    """Can this channel set custom thumbnails? YouTube ties custom thumbnails to a phone-verified channel (the same
    verification that unlocks long uploads), so `status.longUploadsStatus` is used as the signal: "allowed" means verified.
    None means unknown (the call failed or the field is missing); this is a pre-flight hint, the real answer is the upload."""
    try:
        creds = Credentials(token=access_token)
        youtube = build("youtube", "v3", credentials=creds)
        items = youtube.channels().list(part="status", mine=True).execute().get("items", [])
        if not items:
            return {"can_set_thumbnails": None, "detail": "no channel found"}
        status = (items[0].get("status") or {}).get("longUploadsStatus")
        if status == "allowed":
            return {"can_set_thumbnails": True, "detail": status}
        if status in ("eligible", "disallowed"):
            return {"can_set_thumbnails": False, "detail": status}
        return {"can_set_thumbnails": None, "detail": status or "unknown"}
    except Exception as e:  # noqa: BLE001
        return {"can_set_thumbnails": None, "detail": str(e)[:160]}


def set_thumbnail(access_token: str, video_id: str, image_bytes: bytes) -> None:
    """Attaches a custom thumbnail to an already-uploaded video. Requires the youtube.force-ssl scope (not covered by
    youtube.upload alone) and the uploading channel must be phone-verified with Google, otherwise the API answers 403 ("doesn't
    have permissions to upload and set custom video thumbnails") even with a valid token: a YouTube account requirement that
    code cannot work around. The image is converted to a JPEG under 2 MB first, and server-side hiccups (5xx) are retried."""
    import time

    from googleapiclient.errors import HttpError

    data, mimetype = prepare_thumbnail(image_bytes)
    creds = Credentials(token=access_token)
    youtube = build("youtube", "v3", credentials=creds)
    for attempt in range(3):
        try:
            media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mimetype)
            youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
            return
        except HttpError as e:
            if getattr(e.resp, "status", 0) >= 500 and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise
