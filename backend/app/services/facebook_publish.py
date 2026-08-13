"""Facebook Reels publishing via the Graph API's resumable video_reels
endpoint — raw httpx, matching this codebase's convention for Facebook
(accounts.py) and Groq elsewhere, rather than a dedicated SDK.

Untestable until FACEBOOK_APP_ID/FACEBOOK_APP_SECRET exist and a Page is
connected (see accounts.py) — the flow itself follows Meta's documented
3-step Reels upload protocol (start / transfer / finish).
"""
import os
from pathlib import Path

import httpx

GRAPH_API_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


async def upload_reel(page_id: str, page_access_token: str, video_path: str, description: str) -> dict:
    """Uploads a local video file as a Facebook Reel on the given Page.
    Returns {"video_id": ..., "url": ...} on success.
    """
    file_size = Path(video_path).stat().st_size

    async with httpx.AsyncClient(timeout=120) as client:
        # 1. Start the upload session.
        start_resp = await client.post(f"{GRAPH_BASE}/{page_id}/video_reels", data={
            "upload_phase": "start",
            "access_token": page_access_token,
        })
        if start_resp.status_code != 200:
            raise RuntimeError(f"Facebook Reels upload (start) failed: {start_resp.text}")
        start_data = start_resp.json()
        video_id = start_data["video_id"]
        upload_url = start_data["upload_url"]

        # 2. Transfer the file bytes to the provided upload session URL.
        with open(video_path, "rb") as f:
            file_bytes = f.read()
        transfer_resp = await client.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {page_access_token}",
                "offset": "0",
                "file_size": str(file_size),
            },
            content=file_bytes,
        )
        if transfer_resp.status_code != 200:
            raise RuntimeError(f"Facebook Reels upload (transfer) failed: {transfer_resp.text}")

        # 3. Finish — publish the uploaded video as a live Reel.
        finish_resp = await client.post(f"{GRAPH_BASE}/{page_id}/video_reels", data={
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "PUBLISHED",
            "description": description[:2200],
            "access_token": page_access_token,
        })
        if finish_resp.status_code != 200:
            raise RuntimeError(f"Facebook Reels upload (finish) failed: {finish_resp.text}")

    return {"video_id": video_id, "url": f"https://www.facebook.com/reel/{video_id}"}
