"""Free-tier AI-generated scene video — an optional visual source alongside
Pexels stock footage (stock_footage.py). Both feed the same fallback chain
in video_assembly.py's _scene_clip().

Zero-budget design: every paid hosted video provider (fal.ai, Replicate,
Runway...) bills per second of generated video — real money per render on
top of already multi-minute CPU render times, which is exactly why
stock_footage.py chose Pexels over AI video in the first place (see its own
docstring). This module instead chains two genuinely free services:

  1. A still frame for the scene, from Pollinations' free, unlimited,
     no-API-key Flux endpoint (image.pollinations.ai).
  2. That frame animated into a short clip by a public Hugging Face Space
     running a fast/distilled Wan2.1 image-to-video pipeline, called via
     gradio_client with a free Hugging Face account token.

Both steps run on shared, best-effort community infrastructure with no SLA
— queueing, cold starts, a Space owner changing their API, and outright
failures are normal, not bugs. Every function here returns None on any
failure so the caller falls back to Pexels exactly like a missing
PEXELS_API_KEY already does today; AI video is a quality upgrade attempted
best-effort, never a hard dependency the render can fail on.
"""
import os
import shutil
import urllib.parse
from pathlib import Path

from app.services import clip_checks, image_gen

HF_TOKEN = os.getenv("HF_TOKEN")
# Community/official Spaces, tried in order. multimodalart/wan2-1-fast (the
# original choice) now fails server-side with a bare RuntimeError at every
# size/duration (tested Oct 2026, with a valid token), so it was replaced by
# two Spaces confirmed working end-to-end: Lightricks' distilled LTX-Video
# (~16s per 2s clip) and the zerogpu-aoti Wan2.2 build (~26s). Override the
# first with HF_VIDEO_SPACE ("ltx" or "wan22"). Each call spends the free
# Hugging Face account's ZeroGPU quota (a few minutes per day, unpublished) —
# when it runs out the call fails and the scene falls back to Pexels stock.
HF_VIDEO_SPACE = os.getenv("HF_VIDEO_SPACE", "ltx")

AI_VIDEO_AVAILABLE = bool(HF_TOKEN)


def _generate_seed_image(prompt: str, dest_path: Path) -> Path | None:
    """Still frame for the scene — see image_gen.fetch_image for the source
    chain (Pollinations, then the FLUX Space)."""
    return image_gen.fetch_image(prompt[:200], 704, 512, dest_path)


def generate_ai_clip(prompt: str, duration: float, work_dir: Path) -> Path | None:
    """Best-effort: still frame (Pollinations) -> animated clip (HF Space).
    Returns a local video file path, or None if any step in the chain
    failed — the caller treats this exactly like a Pexels miss and moves on
    to the next fallback (video_assembly.py's _scene_clip)."""
    if not AI_VIDEO_AVAILABLE:
        return None
    try:
        from gradio_client import Client, handle_file
    except ImportError:
        return None

    seed_path = work_dir / "ai_seed.jpg"
    if _generate_seed_image(prompt, seed_path) is None:
        return None

    for backend in _backend_order():
        try:
            clip_path = backend(prompt, duration, seed_path, handle_file, Client)
        except Exception:
            # Quota exhausted, Space asleep/changed, timeout, or a ZeroGPU
            # rejection (these raise generic AppErrors with no detail) — try
            # the next Space, then fall back to stock footage.
            continue
        if not (clip_path and os.path.exists(clip_path)):
            continue
        # Quality gate: a black, frozen or noisy clip is worse than stock
        # footage, so reject it and let the next model (then Pexels) have a go.
        ok, _reason = clip_checks.check_generated_clip(clip_path)
        if not ok:
            continue
        dest = work_dir / "ai_clip.mp4"
        shutil.copy(clip_path, dest)
        return dest
    return None


def _video_path(result) -> str | None:
    item = result[0] if isinstance(result, (list, tuple)) else result
    return item.get("video") if isinstance(item, dict) else item


def _ltx(prompt, duration, seed_path, handle_file, Client):
    # `token`, not `hf_token`: the latter doesn't exist on gradio_client 2.x.
    client = Client("Lightricks/ltx-video-distilled", token=HF_TOKEN)
    return _video_path(client.predict(
        prompt=f"{prompt}, smooth cinematic motion",
        negative_prompt="worst quality, inconsistent motion, blurry, jittery, distorted, watermark, text",
        input_image_filepath=handle_file(str(seed_path)), input_video_filepath=None,
        height_ui=512, width_ui=704, mode="image-to-video",
        duration_ui=min(max(duration, 1), 4), ui_frames_to_use=9,
        seed_ui=42, randomize_seed=True, ui_guidance_scale=1, improve_texture_flag=True,
        api_name="/image_to_video",
    ))


def _wan22(prompt, duration, seed_path, handle_file, Client):
    client = Client("zerogpu-aoti/wan2-2-fp8da-aoti-faster", token=HF_TOKEN)
    return _video_path(client.predict(
        input_image=handle_file(str(seed_path)),
        prompt=f"{prompt}, smooth cinematic motion",
        steps=6, duration_seconds=min(max(duration, 1), 4),
        api_name="/generate_video",
    ))


def _backend_order():
    return [_wan22, _ltx] if HF_VIDEO_SPACE == "wan22" else [_ltx, _wan22]
