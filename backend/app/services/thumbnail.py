"""Thumbnail generation via Replicate-hosted FLUX.1-schnell — raw httpx,
matching Groq's pattern elsewhere in this codebase rather than pulling in
Replicate's own SDK for what's fundamentally a couple of REST calls.
"""
import asyncio
import os

import httpx

REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN")
REPLICATE_MODEL = "black-forest-labs/flux-schnell"
REPLICATE_URL = f"https://api.replicate.com/v1/models/{REPLICATE_MODEL}/predictions"

THUMBNAIL_CONFIGURED = bool(REPLICATE_API_TOKEN)


async def generate_thumbnail(prompt: str) -> bytes:
    """Generates a 1024x1024 thumbnail image from a text prompt and returns
    the raw image bytes. Raises RuntimeError with a clear message if
    REPLICATE_API_TOKEN isn't set — same "not configured yet" pattern as
    accounts.py's Facebook handling, not a silent failure.
    """
    if not THUMBNAIL_CONFIGURED:
        raise RuntimeError(
            "Thumbnail generation is not configured yet — REPLICATE_API_TOKEN is unset. "
            "Get one at replicate.com/account/api-tokens and add it to the server's .env."
        )

    headers = {
        "Authorization": f"Bearer {REPLICATE_API_TOKEN}",
        "Content-Type": "application/json",
        "Prefer": "wait",
    }
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(REPLICATE_URL, headers=headers, json={
            "input": {
                "prompt": prompt,
                "aspect_ratio": "1:1",
                "output_format": "png",
                "num_outputs": 1,
            },
        })
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Replicate prediction request failed: {resp.text}")
        prediction = resp.json()

        # "Prefer: wait" resolves synchronously in most cases; poll as a
        # fallback for the rare case it doesn't finish within that window.
        for _ in range(30):
            if prediction["status"] in ("succeeded", "failed", "canceled"):
                break
            await asyncio.sleep(1)
            poll = await client.get(prediction["urls"]["get"], headers=headers)
            prediction = poll.json()

        if prediction["status"] != "succeeded":
            raise RuntimeError(f"Thumbnail generation failed: {prediction.get('error') or prediction['status']}")

        output = prediction["output"]
        image_url = output[0] if isinstance(output, list) else output
        image_resp = await client.get(image_url)
        image_resp.raise_for_status()
        return image_resp.content
