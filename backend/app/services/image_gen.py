"""One place to get a free still image for a prompt, with fallbacks.

Keyed sources come first when configured: Gemini's image model (GEMINI_IMAGE_MODEL; needs billing on the key, the free tier
allows no images), then Cloudflare Workers AI (CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN; a free daily allowance), then
Pollinations with POLLINATIONS_API_KEY. After those: (1) the FLUX.1-schnell Hugging Face Space, which costs a few seconds
of the free account's ZeroGPU quota per image; (2) Pollinations — the keyless
endpoint answers 401/402 from datacenter IPs (confirmed from the production
EC2 box, Oct 2026), so it only works from a residential IP or with
POLLINATIONS_API_KEY (which also makes it the first choice); (3) None — callers decide what to do
(the presenter draws a local avatar, thumbnails skip the AI candidate).
Never raises.
"""
import logging
import os
import re
import time
import urllib.parse
from pathlib import Path

import httpx

log = logging.getLogger("uvicorn.error")

HF_TOKEN = os.getenv("HF_TOKEN")
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY")
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")
CLOUDFLARE_IMAGE_MODEL = os.getenv("CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell")
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "")          # e.g. gemini-3.1-flash-image; off unless set
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("FALLBACK_LLM_KEY")
# Once FLUX says the day's GPU allowance is spent, asking again only costs ~10 s per picture: skip it for a while.
FLUX_COOLDOWN = 30 * 60
_flux_spent_until = 0.0
# Long enough for the typed words, what the thing looks like and the framing (image_prompt.py); the end used to be cut at 250.
MAX_PROMPT = 480


def _pollinations(prompt: str, width: int, height: int, dest: Path) -> bool:
    quoted = urllib.parse.quote(prompt[:MAX_PROMPT])
    if POLLINATIONS_API_KEY:
        url, headers = f"https://gen.pollinations.ai/image/{quoted}", {"Authorization": f"Bearer {POLLINATIONS_API_KEY}"}
    else:
        url, headers = f"https://image.pollinations.ai/prompt/{quoted}", {}
    try:
        with httpx.Client(timeout=40, follow_redirects=True) as client:
            resp = client.get(url, params={"width": width, "height": height, "nologo": "true"}, headers=headers)
            wait = _free_limit_wait(resp)
            if wait is not None:     # keyless limit: one image per 45 s per server; a short wait is cheaper than giving up
                time.sleep(wait)
                resp = client.get(url, params={"width": width, "height": height, "nologo": "true"}, headers=headers)
        if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image/"):
            dest.write_bytes(resp.content)
            _crop_watermark_band(dest)
            return True
    except httpx.HTTPError:
        pass
    return False


MAX_FREE_LIMIT_WAIT = 20


def _free_limit_wait(resp: httpx.Response) -> float | None:
    """Seconds to wait before one retry when Pollinations answers "Free limit reached ... Retry after Ns"; None = do not retry."""
    if resp.status_code not in (402, 429):
        return None
    m = re.search(r"[Rr]etry after (\d+)\s*s", resp.text[:500])
    if not m or int(m.group(1)) > MAX_FREE_LIMIT_WAIT:
        return None
    return int(m.group(1)) + 1.0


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


def _save_cover(raw: bytes, width: int, height: int, dest: Path) -> bool:
    """The picture cropped (centre) and scaled to exactly width x height; for sources that only make fixed sizes."""
    import io

    from PIL import Image

    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:  # noqa: BLE001
        return False
    k = max(width / im.width, height / im.height)
    im = im.resize((max(width, round(im.width * k)), max(height, round(im.height * k))), Image.LANCZOS)
    left, top = (im.width - width) // 2, (im.height - height) // 2
    im.crop((left, top, left + width, top + height)).save(dest, "JPEG", quality=92)
    return True


def _cloudflare(prompt: str, width: int, height: int, dest: Path) -> bool:
    """FLUX.1-schnell on Cloudflare Workers AI (free daily allowance). It draws a square picture; it is cropped to the size asked."""
    if not (CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN):
        return False
    import base64

    url = f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_IMAGE_MODEL}"
    try:
        resp = httpx.post(url, headers={"Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"},
                          json={"prompt": prompt[:MAX_PROMPT * 2], "steps": 6}, timeout=60)
        if resp.status_code != 200:
            log.info("Cloudflare image failed: %s %s", resp.status_code, resp.text[:160])
            return False
        if resp.headers.get("content-type", "").startswith("image/"):
            return _save_cover(resp.content, width, height, dest)
        data = (resp.json().get("result") or {}).get("image")
        return bool(data) and _save_cover(base64.b64decode(data), width, height, dest)
    except Exception as e:  # noqa: BLE001
        log.info("Cloudflare image failed: %s", str(e)[:160])
        return False


GEMINI_RATIOS = {"1:1": 1.0, "16:9": 16 / 9, "9:16": 9 / 16, "4:3": 4 / 3, "3:4": 3 / 4}


def _gemini(prompt: str, width: int, height: int, dest: Path) -> bool:
    """Google's Gemini image model, only when GEMINI_IMAGE_MODEL is set (it needs billing on the key)."""
    if not (GEMINI_IMAGE_MODEL and GEMINI_API_KEY):
        return False
    import base64

    ratio = min(GEMINI_RATIOS, key=lambda r: abs(GEMINI_RATIOS[r] - width / height))
    try:
        resp = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_IMAGE_MODEL}:generateContent",
            headers={"x-goog-api-key": GEMINI_API_KEY}, timeout=90,
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}},
        )
        if resp.status_code != 200:
            log.info("Gemini image failed: %s %s", resp.status_code, resp.text[:160])
            return False
        for part in resp.json()["candidates"][0]["content"]["parts"]:
            if "inlineData" in part:
                return _save_cover(base64.b64decode(part["inlineData"]["data"]), width, height, dest)
    except Exception as e:  # noqa: BLE001
        log.info("Gemini image failed: %s", str(e)[:160])
    return False


def available(good_only: bool = False) -> bool:
    """Whether any picture source is worth trying right now (a spent FLUX allowance with nothing else configured is not)."""
    return bool(GEMINI_IMAGE_MODEL and GEMINI_API_KEY) or bool(CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN) \
        or bool(POLLINATIONS_API_KEY) or time.time() >= _flux_spent_until or not good_only


def _flux_space(prompt: str, width: int, height: int, dest: Path) -> bool:
    """FLUX.1-schnell on its free Hugging Face Space. The account's daily GPU allowance runs out after a handful of pictures
    ("exceeded your ZeroGPU runs limit"); the Space also gives anonymous callers a small allowance of their own, so the same
    request is tried once without the token before giving up."""
    global _flux_spent_until
    if time.time() < _flux_spent_until:
        return False
    try:
        from gradio_client import Client
        from PIL import Image
    except Exception:  # noqa: BLE001
        return False
    spent = 0
    for token in ([HF_TOKEN] if HF_TOKEN else []) + [None]:
        try:
            client = Client("black-forest-labs/FLUX.1-schnell", token=token, verbose=False)
            result = client.predict(
                prompt=prompt[:MAX_PROMPT], seed=0, randomize_seed=True,
                width=max(256, min(1024, width // 32 * 32)), height=max(256, min(1024, height // 32 * 32)),
                num_inference_steps=4, api_name="/infer",
            )
            path = result[0] if isinstance(result, (list, tuple)) else result
            Image.open(path).convert("RGB").save(dest, "JPEG", quality=92)
            return True
        except Exception as e:  # noqa: BLE001
            log.info("FLUX Space %s failed: %s", "with the account token" if token else "anonymously", str(e)[:160])
            spent += "ZeroGPU" in str(e) or "quota" in str(e).lower()
    if spent and spent == len(([HF_TOKEN] if HF_TOKEN else []) + [None]):
        _flux_spent_until = time.time() + FLUX_COOLDOWN
    return False


def fetch_image(prompt: str, width: int, height: int, dest: Path, good_only: bool = False) -> Path | None:
    """good_only skips keyless Pollinations: it answers from the server again, but with soft, low-detail pictures that looked worse
    than a real stock photo as a full thumbnail."""
    # FLUX first: no watermark and the better faces. Pollinations is the
    # fallback (and the first choice only when its API key is configured).
    order = (_gemini, _cloudflare) + ((_pollinations, _flux_space) if POLLINATIONS_API_KEY else (_flux_space, _pollinations))
    for source in order:
        if good_only and source is _pollinations and not POLLINATIONS_API_KEY:
            continue
        if source(prompt, width, height, dest):
            return dest
    return None
