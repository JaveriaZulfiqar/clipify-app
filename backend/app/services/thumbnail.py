"""Thumbnail generation. Four sources feed the candidate picker:

- Designed layout templates (split / big-number / before-after) composited
  from real frames of the project's own video with FFmpeg filters — pure
  image compositing, no model and no account. Layout usually moves CTR more
  than image quality does, so these sit alongside the raw frame candidates.

- Real frames pulled from the project's own assembled video, with the title
  text burned over them — needs no external account at all, so this is what
  runs by default.
- A genuinely AI-generated background (not a video frame) from Pollinations'
  free, unlimited, no-API-key Flux endpoint — a free alternative to actual
  image generation rather than the paid path below.
- Replicate-hosted FLUX.1-schnell — a paid, higher-quality AI-generated
  image, used only when REPLICATE_API_TOKEN is configured. Off by default;
  the two paths above already cover "AI thumbnail" and "real frame" at zero
  cost.

The title text itself doesn't have to be typed by hand either: when no
prompt is given, generate_thumbnail_title asks Groq (already used for
script generation) to write a short, punchy title from the script, MrBeast-
short-form style — falling back to the script's own opening words if Groq
is unconfigured or the call fails, so this is a nicety, never a hard
requirement.
"""
import asyncio
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import urllib.parse
from pathlib import Path

import httpx

from app.services import image_gen, llm_provider, thumbnail_checks, thumbnail_frames

REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN")
REPLICATE_MODEL = "black-forest-labs/flux-schnell"
REPLICATE_URL = f"https://api.replicate.com/v1/models/{REPLICATE_MODEL}/predictions"

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

THUMBNAIL_CONFIGURED = True  # the FFmpeg fallback needs no configuration

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


async def generate_thumbnail_title(script_text: str, project_title: str = "") -> str:
    """Best-effort short, punchy thumbnail title derived from the script, so
    a user never has to type one by hand. Falls back to the project's own title
    (cut to a short headline) if the model is unavailable or answers with
    nothing; the script's opening words are the last resort. A thumbnail once
    read "IMAGINE A SEASONED TEACHER OPENING A": the model had spent its whole
    20-token budget thinking and the script's first six words were used."""
    from app.services.thumbnail_brief import headline_from_title

    fallback = headline_from_title(project_title) if project_title.strip() else (" ".join(script_text.split()[:6]).strip() or "Watch This")
    if not GROQ_API_KEY or not script_text.strip():
        return fallback
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await llm_provider.post_chat(client, {
                "model": "openai/gpt-oss-120b",
                "messages": [
                    {"role": "system", "content": (
                        "Write ONE short, punchy YouTube Shorts/TikTok thumbnail title "
                        "(max 6 words) for the video described below — the MrBeast/"
                        "curiosity-hook style. Reply with only the title, no quotes, no punctuation."
                    )},
                    {"role": "user", "content": script_text[:1500]},
                ],
                "temperature": 0.9, "max_tokens": 600,   # gpt-oss thinks first; 20 left nothing for the answer
            })
            resp.raise_for_status()
            title = (resp.json()["choices"][0]["message"].get("content") or "").strip().strip('"').strip("'")
            return title[:60] if title else fallback
    except Exception:
        return fallback


async def generate_thumbnail_image_prompt(script_text: str) -> str:
    """A concrete VISUAL scene description for the AI-generated background
    candidate — deliberately a separate call from generate_thumbnail_title
    above. That title is clickbait TEXT ("5 Facts Colleges Don't Tell You");
    feeding clickbait text straight to an image model produces whatever
    generic scene loosely matches those words (a literal "watch this" prompt
    renders essentially random imagery) rather than something that actually
    looks like the video's topic. This asks for objects/setting/mood instead,
    so a college-admissions script yields "graduation cap and diploma on a
    campus lawn" rather than nothing topic-specific at all. Falls back to a
    generic-but-harmless prompt on any failure — never blocks thumbnail
    generation over this one nicety."""
    fallback = "an eye-catching, colorful abstract background, cinematic lighting"
    if not GROQ_API_KEY or not script_text.strip():
        return fallback
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await llm_provider.post_chat(client, {
                "model": "openai/gpt-oss-120b",
                "messages": [
                    {"role": "system", "content": (
                        "Describe, in one sentence, a concrete visual scene for a thumbnail image "
                        "background that matches the topic of the script below — real objects, "
                        "setting, and mood (e.g. 'a graduation cap and diploma on a sunlit college "
                        "campus lawn, cinematic'). No on-screen text, no words or letters in the "
                        "image, no camera/photo jargon. Reply with only the scene description."
                    )},
                    {"role": "user", "content": script_text[:1500]},
                ],
                "temperature": 0.8, "max_tokens": 600,
            })
            resp.raise_for_status()
            desc = resp.json()["choices"][0]["message"]["content"].strip().strip('"').strip("'")
            return desc[:250] if desc else fallback
    except Exception:
        return fallback


async def _generate_thumbnail_replicate(prompt: str) -> bytes:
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


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "’")  # ffmpeg drawtext can't escape a literal quote inside a quoted string
        .replace("%", "\\%")
    )


def _drawtext_lines(prompt: str) -> str:
    """Up to 3 centered, bold-outlined lines in the lower part of the frame, large enough to read in a phone feed and clear of the
    bottom edge (the duration badge sits in the bottom-right corner). drawtext has no wrapping, so lines are pre-wrapped in Python
    and each is its own drawtext filter, stacked bottom-up."""
    lines = textwrap.wrap(prompt.strip(), width=16, max_lines=3, placeholder="…")[:3] or ["Untitled"]
    filters = []
    n = len(lines)
    for i, line in enumerate(lines):
        escaped = _escape_drawtext(line.upper())
        offset_from_bottom = (n - i) * 104 + 36          # bottom line sits 36 px above the edge; earlier lines stack upward
        filters.append(
            f"drawtext=text='{escaped}':fontsize=88:fontcolor=white:"
            f"borderw=8:bordercolor=black@0.9:x=(w-text_w)/2:y=h-{offset_from_bottom}"
        )
    return ",".join(filters)


def _probe_duration_seconds(path: str) -> float:
    probe = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True,
    )
    try:
        return float(probe.stdout.strip())
    except ValueError:
        return 3.0


# Evenly-spread candidate points through the clip (as a fraction of total
# duration) for the multi-frame picker — a fixed single fraction (the old
# 0.15 default, kept below for the non-candidate single-shot path) is a
# coin flip on relevance: whatever b-roll happens to be playing at that one
# instant. Letting the user see several and pick beats guessing better. Kept
# to 3 (plus the AI-generated background candidate below) to land around
# the 3-4 options a MrBeast-style picker actually needs, not a long grid.
CANDIDATE_FRACTIONS = [0.15, 0.45, 0.75]
AI_IMAGE_WAIT = 40   # seconds the AI picture service may take before the candidates go out without it


def _render_frame_thumbnail(video_bytes: bytes, prompt: str, seek_fraction: float = 0.15) -> bytes:
    """Extracts a frame at `seek_fraction` of the way through the project's
    assembled video and overlays the prompt as bold caption text — a real
    thumbnail with zero external dependencies. Runs synchronously (a single
    fast ffmpeg call, not a multi-minute render) so it's fine to call
    directly from a request handler, unlike video assembly."""
    with tempfile.TemporaryDirectory(prefix="clipify_thumb_") as tmp:
        in_path = os.path.join(tmp, "in.mp4")
        out_path = os.path.join(tmp, "out.png")
        with open(in_path, "wb") as f:
            f.write(video_bytes)

        duration = _probe_duration_seconds(in_path)
        # Clamped away from the very start/end — skips a possible black/fade
        # frame without landing so late the clip could already be over.
        seek = max(0.2, min(duration * seek_fraction, max(duration - 0.2, 0.2)))

        # 16:9 (1280x720), YouTube's thumbnail shape: the vertical frame sits sharp in the middle over a blurred, darkened
        # copy of itself. (It used to be a 1080x1080 square, which YouTube does not list as a thumbnail shape.)
        fc = ("[0:v]split[a][b];[a]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=24:3,eq=brightness=-0.10[bg];"
              f"[b]scale=-2:720[fg];[bg][fg]overlay=(W-w)/2:0,{_drawtext_lines(prompt)}[v]")
        result = subprocess.run(
            [FFMPEG, "-y", "-ss", f"{seek:.2f}", "-i", in_path, "-filter_complex", fc, "-map", "[v]", "-frames:v", "1", out_path],
            capture_output=True,
        )
        if result.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError(f"Thumbnail frame extraction failed: {result.stderr.decode(errors='ignore')}")

        with open(out_path, "rb") as f:
            return f.read()


def _plain_frame(video_bytes: bytes, fraction: float) -> bytes | None:
    """The frame at `fraction` with no text on it (JPEG), used to measure what the picture shows: CLIP also reads words burned into an
    image, so a headline would otherwise raise the topic score by itself."""
    try:
        with tempfile.TemporaryDirectory(prefix="clipify_thumb_plain_") as tmp:
            in_path, out_path = os.path.join(tmp, "in.mp4"), os.path.join(tmp, "o.jpg")
            with open(in_path, "wb") as f:
                f.write(video_bytes)
            duration = _probe_duration_seconds(in_path)
            seek = max(0.2, min(duration * fraction, max(duration - 0.2, 0.2)))
            r = subprocess.run([FFMPEG, "-y", "-ss", f"{seek:.2f}", "-i", in_path, "-frames:v", "1", "-vf", "scale=-2:480", out_path], capture_output=True)
            return open(out_path, "rb").read() if r.returncode == 0 and os.path.exists(out_path) else None
    except Exception:  # noqa: BLE001
        return None


def generate_thumbnail_from_frame(video_bytes: bytes, prompt: str) -> bytes:
    return _render_frame_thumbnail(video_bytes, prompt)


THUMB_SIZE = 1080  # legacy square size, no longer used by the templates
THUMB_W, THUMB_H = 1280, 720
TEMPLATE_NAMES = ["split", "bignum", "beforeafter"]


def _text_block(text: str, *, wrap: int, fontsize: int, line_h: int, x: str, color: str,
                border: int = 6, center_y: str = "h/2", max_lines: int = 4) -> str:
    """drawtext chain for a multi-line, vertically centred text block —
    drawtext has no wrapping, so lines are pre-wrapped here (same approach
    as _drawtext_lines, which anchors to the bottom instead)."""
    lines = textwrap.wrap(text.strip().upper(), width=wrap, max_lines=max_lines, placeholder="…")[:max_lines] or ["UNTITLED"]
    n = len(lines)
    parts = []
    for i, line in enumerate(lines):
        y = f"{center_y}-{n * line_h}/2+{i * line_h}"
        parts.append(
            f"drawtext=text='{_escape_drawtext(line)}':fontsize={fontsize}:fontcolor={color}:"
            f"borderw={border}:bordercolor=black@0.9:x={x}:y={y}"
        )
    return ",".join(parts)


def _extract_hook(title: str) -> tuple[str, str]:
    """Splits a title into (big hook, remainder) for the big-number layout:
    the first number-ish token if there is one ("7 mistakes" -> "7"), else
    the first word."""
    match = re.search(r"\d[\d,.]*\s?(?:%|[kKmMbBxX]\b|\+)?", title)
    if match:
        hook = match.group(0).strip()
        rest = " ".join((title[:match.start()] + " " + title[match.end():]).split()).strip(" -:,.")
        return hook, rest or title
    words = title.strip().split(None, 1)
    return (words[0], words[1] if len(words) > 1 else "") if words else ("WOW", "")


def _render_template_thumbnail(video_bytes: bytes, title: str, template: str, primary: float = 0.3, secondary: float = 0.85) -> bytes:
    """One designed layout from frames of the project's own video. Same
    synchronous single-ffmpeg-call shape as _render_frame_thumbnail."""
    if template not in TEMPLATE_NAMES:
        raise ValueError(f"unknown thumbnail template: {template}")
    W, H = THUMB_W, THUMB_H      # 16:9 like YouTube's thumbnail shape (these layouts used to be 1080x1080 squares)
    with tempfile.TemporaryDirectory(prefix="clipify_thumb_tpl_") as tmp:
        in_path = os.path.join(tmp, "in.mp4")
        out_path = os.path.join(tmp, "out.png")
        with open(in_path, "wb") as f:
            f.write(video_bytes)
        duration = _probe_duration_seconds(in_path)

        def seek_at(fraction: float) -> str:
            return f"{max(0.2, min(duration * fraction, max(duration - 0.2, 0.2))):.2f}"

        inputs = ["-ss", seek_at(primary), "-i", in_path]
        if template == "split":
            # Frame on the left, solid panel with a big accent-coloured title on the right.
            fc = (
                f"[0:v]scale={W // 2}:{H}:force_original_aspect_ratio=increase,crop={W // 2}:{H}[l];"
                f"color=c=0x14110f:s={W // 2}x{H}:d=1[p];"
                f"[p]{_text_block(title, wrap=10, fontsize=68, line_h=84, x='(w-text_w)/2+7', border=5, color='0xffd23f')},"
                f"drawbox=x=0:y=0:w=14:h=ih:color=0xffd23f:t=fill[r];"
                f"[l][r]hstack=inputs=2,format=rgb24"
            )
        elif template == "bignum":
            hook, rest = _extract_hook(title)
            big = hook.upper()
            size = 380 if len(big) <= 2 else 260 if len(big) <= 4 else 150
            fc = (
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"eq=brightness=-0.28:saturation=1.2,"
                f"drawtext=text='{_escape_drawtext(big)}':fontsize={size}:fontcolor=0xffd23f:"
                f"borderw=10:bordercolor=black@0.95:x=(w-text_w)/2:y=h*0.30-text_h/2"
            )
            if rest:
                fc += "," + _text_block(rest, wrap=20, fontsize=70, line_h=86, x="(w-text_w)/2", color="white", center_y="h*0.72", max_lines=3)
        else:  # beforeafter
            inputs += ["-ss", seek_at(secondary), "-i", in_path]
            fc = (
                f"[0:v]scale={W // 2}:{H}:force_original_aspect_ratio=increase,crop={W // 2}:{H}[a];"
                f"[1:v]scale={W // 2}:{H}:force_original_aspect_ratio=increase,crop={W // 2}:{H}[b];"
                f"[a][b]hstack=inputs=2,"
                f"drawbox=x={W // 2 - 6}:y=0:w=12:h=ih:color=white:t=fill,"
                f"drawtext=text='BEFORE':fontsize=64:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=18:x=({W // 2}-text_w)/2:y=48,"
                f"drawtext=text='AFTER':fontsize=64:fontcolor=0x14110f:box=1:boxcolor=0xffd23f:boxborderw=18:x={W // 2}+({W // 2}-text_w)/2:y=48,"
                f"{_drawtext_lines(title)}"
            )
        result = subprocess.run(
            [FFMPEG, "-y", *inputs, "-filter_complex", fc, "-frames:v", "1", out_path],
            capture_output=True,
        )
        if result.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError(f"Thumbnail template '{template}' failed: {result.stderr.decode(errors='ignore')[-400:]}")
        with open(out_path, "rb") as f:
            return f.read()


async def _generate_ai_background_thumbnail(image_prompt: str, overlay_text: str, clean_out: dict | None = None) -> bytes | None:
    """A genuinely AI-generated background (not a video frame), from
    Pollinations' free, no-key Flux endpoint — `image_prompt` is a visual
    scene description (generate_thumbnail_image_prompt), not the on-screen
    title; `overlay_text` (the punchy title) is burned on top separately, the
    same bold-text-over-image look as the frame candidates. Best-effort:
    returns None on any failure so the picker just shows one fewer candidate
    rather than erroring the whole request, same contract as every other
    free-tier integration in this codebase (Pexels, ai_video.py)."""
    with tempfile.TemporaryDirectory(prefix="clipify_thumb_ai_") as tmp:
        bg_path = os.path.join(tmp, "bg.jpg")
        out_path = os.path.join(tmp, "out.png")
        fetched = await asyncio.to_thread(image_gen.fetch_image, image_prompt, 1080, 1080, Path(bg_path))
        if fetched is None:
            return None
        if clean_out is not None:
            try:
                clean_out["ai"] = open(bg_path, "rb").read()
            except OSError:
                pass

        vf = f"scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,{_drawtext_lines(overlay_text)}"
        result = subprocess.run(
            [FFMPEG, "-y", "-i", bg_path, "-vf", vf, "-frames:v", "1", out_path],
            capture_output=True,
        )
        if result.returncode != 0 or not os.path.exists(out_path):
            return None
        with open(out_path, "rb") as f:
            return f.read()


def _smart_fractions(video_bytes: bytes) -> list[float]:
    """Time points of the best-looking frames (thumbnail_frames.py), or [] to fall back to the fixed points."""
    with tempfile.TemporaryDirectory(prefix="clipify_thumb_pick_") as tmp:
        path = os.path.join(tmp, "in.mp4")
        with open(path, "wb") as f:
            f.write(video_bytes)
        duration = _probe_duration_seconds(path)
        return thumbnail_frames.best_fractions(path, duration, FFMPEG, k=len(CANDIDATE_FRACTIONS))


async def generate_thumbnail_candidates(video_bytes: bytes, title: str, script_text: str = "",
                                        image_prompt: str | None = None, clean_out: dict | None = None) -> list[tuple[str, bytes]]:
    """Renders the candidates the picker shows: the best-scoring frames of the video (thumbnail_frames.py; the three fixed points
    CANDIDATE_FRACTIONS when no frame could be measured), one genuinely AI-generated background (best effort) and the designed
    layouts. Each item is (label, image_bytes); label is a seek fraction (frame candidates), "ai" or "template:<name>".
    `title` is the on-screen text burned onto every candidate; `image_prompt` (the brief's "subject") describes what the AI
    background must show, so it is about this video and not a generic scene. When `clean_out` is given it is filled with
    label -> a text-free picture of each candidate, for measuring the topic match."""
    image_prompt = image_prompt or await generate_thumbnail_image_prompt(script_text or title)
    # The AI picture is the slowest step (~8 s on the server) and needs nothing from the video, so it runs while the frames are picked
    # and rendered. A picture service that does not answer within AI_IMAGE_WAIT seconds is skipped: one candidate fewer, not a stall.
    ai_task = asyncio.create_task(asyncio.wait_for(_generate_ai_background_thumbnail(image_prompt, title, clean_out), AI_IMAGE_WAIT))
    fractions = await asyncio.to_thread(_smart_fractions, video_bytes) or CANDIDATE_FRACTIONS
    candidates: list[tuple[str, bytes]] = [
        (str(round(frac, 3)), _render_frame_thumbnail(video_bytes, title, frac)) for frac in fractions
    ]
    if clean_out is not None:
        for label, _ in candidates:
            plain = await asyncio.to_thread(_plain_frame, video_bytes, float(label))
            if plain:
                clean_out[label] = plain
    try:
        ai_image = await ai_task
    except Exception:  # noqa: BLE001 (timeout or any failure of the picture service)
        ai_image = None
    if ai_image is not None:
        candidates.append(("ai", ai_image))
    primary, secondary = fractions[0], fractions[-1]
    for template in TEMPLATE_NAMES:
        # A template failing (odd video, ffmpeg build without a filter) just
        # means one fewer option — never an error for the whole picker.
        try:
            candidates.append((f"template:{template}", _render_template_thumbnail(video_bytes, title, template, primary, secondary)))
            if clean_out is not None:
                plain = await asyncio.to_thread(_plain_frame, video_bytes, primary)
                if plain:
                    clean_out[f"template:{template}"] = plain
        except (RuntimeError, ValueError):
            continue
    # Technical sanity check (services/thumbnail_checks.py): a malformed, blank or too-small candidate is dropped before the
    # user sees it. Never raises, and never removes every candidate.
    try:
        candidates, _ = thumbnail_checks.filter_candidates(candidates)
    except Exception:  # noqa: BLE001
        pass
    return candidates


async def generate_thumbnail(prompt: str, video_bytes: bytes | None = None) -> bytes:
    """Generates a thumbnail image from a text prompt. Prefers Replicate's
    text-to-image model when configured; otherwise (the default) falls back
    to overlaying the prompt over a real frame from the project's video —
    raises only if neither path is available (Replicate unconfigured AND no
    assembled video to pull a frame from yet)."""
    if REPLICATE_API_TOKEN:
        return await _generate_thumbnail_replicate(prompt)
    if video_bytes is None:
        raise RuntimeError(
            "This project has no assembled video yet to build a thumbnail from — "
            "assemble one in Video Assembly first, or add REPLICATE_API_TOKEN to "
            "generate a thumbnail from the text prompt alone."
        )
    return await asyncio.to_thread(generate_thumbnail_from_frame, video_bytes, prompt)
