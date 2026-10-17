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
    if "insufficient" in low or "401" in low or "invalid_grant" in low:
        return THUMBNAIL_PREFIX + "this account's YouTube permission is out of date. Reconnect the account in Accounts, then press \"Retry thumbnail\"."
    return THUMBNAIL_PREFIX + text[:600]


def set_thumbnail(access_token: str, video_id: str, image_bytes: bytes) -> None:
    """Attaches a custom thumbnail to an already-uploaded video. Requires the
    youtube.force-ssl scope (not covered by youtube.upload alone) and — this
    is a YouTube account requirement, not something this call can work around —
    the uploading channel must be phone-verified with Google; otherwise the API
    rejects this with a 403 ("youtubeSignupRequired") even with a valid token.
    """
    creds = Credentials(token=access_token)
    youtube = build("youtube", "v3", credentials=creds)
    media = MediaIoBaseUpload(io.BytesIO(image_bytes), mimetype="image/png")
    youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
