"""One place to get a free still image for a prompt, with fallbacks.

Order: (1) the FLUX.1-schnell Hugging Face Space, which costs a few seconds
of the free account's ZeroGPU quota per image; (2) Pollinations — the keyless
endpoint answers 401/402 from datacenter IPs (confirmed from the production
EC2 box, Oct 2026), so it only works from a residential IP or with
POLLINATIONS_API_KEY (which also makes it the first choice); (3) None — callers decide what to do
(the presenter draws a local avatar, thumbnails skip the AI candidate).
Never raises.
"""
import os
import urllib.parse
from pathlib import Path

import httpx

HF_TOKEN = os.getenv("HF_TOKEN")
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY")


def _pollinations(prompt: str, width: int, height: int, dest: Path) -> bool:
    quoted = urllib.parse.quote(prompt[:250])
    if POLLINATIONS_API_KEY:
        url, headers = f"https://gen.pollinations.ai/image/{quoted}", {"Authorization": f"Bearer {POLLINATIONS_API_KEY}"}
    else:
        url, headers = f"https://image.pollinations.ai/prompt/{quoted}", {}
    try:
        with httpx.Client(timeout=40, follow_redirects=True) as client:
            resp = client.get(url, params={"width": width, "height": height, "nologo": "true"}, headers=headers)
        if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image/"):
            dest.write_bytes(resp.content)
            _crop_watermark_band(dest)
            return True
    except httpx.HTTPError:
        pass
    return False


def _crop_watermark_band(path: Path) -> None:
    """Pollinations stamps a small badge in the bottom strip even with
    nologo=true; trimming the bottom 6% removes it (the image stays usable)."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            w, h = im.size
            im.convert("RGB").crop((0, 0, w, int(h * 0.94))).save(path, "JPEG", quality=92)
    except Exception:
        pass


def _flux_space(prompt: str, width: int, height: int, dest: Path) -> bool:
    if not HF_TOKEN:
        return False
    try:
        from gradio_client import Client
        from PIL import Image

        client = Client("black-forest-labs/FLUX.1-schnell", token=HF_TOKEN)
        result = client.predict(
            prompt=prompt[:300], seed=0, randomize_seed=True,
            width=max(256, min(1024, width // 32 * 32)), height=max(256, min(1024, height // 32 * 32)),
            num_inference_steps=4, api_name="/infer",
        )
        path = result[0] if isinstance(result, (list, tuple)) else result
        Image.open(path).convert("RGB").save(dest, "JPEG", quality=92)
        return True
    except Exception:
        return False


def fetch_image(prompt: str, width: int, height: int, dest: Path) -> Path | None:
    # FLUX first: no watermark and the better faces. Pollinations is the
    # fallback (and the first choice only when its API key is configured).
    order = (_pollinations, _flux_space) if POLLINATIONS_API_KEY else (_flux_space, _pollinations)
    for source in order:
        if source(prompt, width, height, dest):
            return dest
    return None
