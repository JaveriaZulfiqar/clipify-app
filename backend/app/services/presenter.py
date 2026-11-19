"""AI presenter narration — an optional visual source for a whole assembly,
alongside Pexels stock footage and AI-generated scenes (ai_video.py), for a
project that wants a talking on-screen presenter instead of B-roll.

Same zero-budget shape as ai_video.py: a still portrait (illustrated or
photoreal, from Pollinations' free no-key endpoint) animated into a
lip-synced clip by a free community Hugging Face Space running SadTalker,
driven by that scene's own slice of the real voiceover audio — so the
presenter's mouth moves to the words actually being spoken at that point,
not a generic loop. One portrait is generated once per assembly (see
generate_presenter_portrait) and reused for every scene, so the same face
appears throughout instead of a different random one each cut.

Both steps run on shared, best-effort community infrastructure with no SLA
— queueing, cold starts, a Space owner changing their API, and outright
failures are normal, not bugs (confirmed directly: the original
vinthony/SadTalker Space is currently in a broken BUILD_ERROR state). Every
function here returns None on any failure so the caller falls back to
stock/color for that scene exactly like a missing PEXELS_API_KEY already
does today.
"""
import os
import shutil
import urllib.parse
from pathlib import Path

import subprocess

from app.services import image_gen, lipsync

HF_TOKEN = os.getenv("HF_TOKEN")
# vinthony/SadTalker (the original author's Space, and the one most
# tutorials/docs link to) is currently in a broken BUILD_ERROR state —
# confirmed via the HF Spaces runtime API, Sep 2026. This community fork
# exposes the same /test API and was the one actually confirmed reachable
# (its view_api() schema loads and its /test endpoint accepts real
# requests) — swap via env var if this one goes down or turns out
# unreliable on its free cpu-basic hardware tier; that's the tradeoff of
# "free".
HF_PRESENTER_SPACE = os.getenv("HF_PRESENTER_SPACE", "John6666/SadTalker")

# "wav2lip" (default): real lip-sync run on this server's own CPU (lipsync.py)
# when the portrait has a detectable face; otherwise "reactive" below.
# "reactive": a local, zero-cost, GPU-free animation — the portrait
# pulses and bobs with the loudness of that scene's real voiceover, with an
# equalizer under it. It is NOT lip-sync; it's the podcast-avatar look, and it
# always works. "lipsync": try the SadTalker Space first and only fall back to
# reactive when it fails. Every free lip-sync Space tested (Oct 2026) was
# broken, CPU-only (>6 min for 3s), or capped by the ~4 min/day free ZeroGPU
# quota, so lip-sync is opt-in until a paid GPU is available.
PRESENTER_MODE = os.getenv("PRESENTER_MODE", "wav2lip")

PRESENTER_AVAILABLE = True  # the reactive renderer needs no credentials

PRESENTER_STYLES = {
    "avatar": "a friendly cartoon-style illustrated avatar character, head and shoulders, facing camera, plain solid-color background",
    "photoreal": "a photorealistic portrait of a person, head and shoulders, professional studio lighting, facing camera, plain neutral background",
}
DEFAULT_PRESENTER_STYLE = "avatar"

# Character pack for the cartoon presenter: six fixed looks (skin, hair, shirt, background) so a channel can keep the same presenter in
# every video. Drawn by our own code, so there is nothing to license. Without a choice the look is random for each video, as before.
CHARACTERS = {
    "maya":  {"label": "Maya",  "skin": (241, 194, 160), "hair": (40, 30, 28),   "shirt": (200, 70, 80),   "bg": ((150, 80, 120), (60, 30, 70))},
    "omar":  {"label": "Omar",  "skin": (198, 150, 110), "hair": (30, 28, 26),   "shirt": (46, 110, 200),  "bg": ((70, 90, 150), (30, 40, 80))},
    "zoya":  {"label": "Zoya",  "skin": (214, 164, 124), "hair": (90, 55, 30),   "shirt": (60, 150, 110),  "bg": ((60, 140, 140), (20, 60, 70))},
    "sam":   {"label": "Sam",   "skin": (255, 224, 200), "hair": (190, 140, 60), "shirt": (240, 170, 50),  "bg": ((70, 90, 150), (30, 40, 80))},
    "noor":  {"label": "Noor",  "skin": (160, 114, 82),  "hair": (30, 40, 90),   "shirt": (200, 70, 80),   "bg": ((60, 140, 140), (20, 60, 70))},
    "leo":   {"label": "Leo",   "skin": (141, 100, 70),  "hair": (120, 40, 60),  "shirt": (46, 110, 200),  "bg": ((150, 80, 120), (60, 30, 70))},
}
CHARACTER_PREFIX = "character:"


def _palette(seed_text: str, skins: list):
    """(skin, hair, shirt, (bg_top, bg_bottom)). A seed of the form 'character:<key>' picks that character's fixed look; any other
    seed picks at random exactly as before."""
    if seed_text.startswith(CHARACTER_PREFIX) and seed_text[len(CHARACTER_PREFIX):] in CHARACTERS:
        c = CHARACTERS[seed_text[len(CHARACTER_PREFIX):]]
        return c["skin"], c["hair"], c["shirt"], c["bg"]
    import random
    rnd = random.Random(seed_text)
    skin = rnd.choice(skins)
    hair = rnd.choice([(40, 30, 28), (90, 55, 30), (190, 140, 60), (30, 40, 90), (120, 40, 60)])
    shirt = rnd.choice([(46, 110, 200), (200, 70, 80), (60, 150, 110), (240, 170, 50)])
    bg = rnd.choice([((70, 90, 150), (30, 40, 80)), ((150, 80, 120), (60, 30, 70)), ((60, 140, 140), (20, 60, 70))])
    return skin, hair, shirt, bg


def _seed_for(portrait_path: str) -> str:
    """What drew this portrait: the character key written next to it, or the folder name (random look) as before."""
    side = Path(portrait_path).with_suffix(".character")
    try:
        if side.exists():
            return side.read_text().strip()
    except OSError:
        pass
    return str(Path(portrait_path).parent)


def _draw_avatar(seed_text: str, dest_path: Path) -> Path | None:
    """Flat-illustration avatar drawn locally with PIL — the always-available
    fallback when no image service answers. Deterministic per seed_text."""
    try:
        from PIL import Image, ImageDraw

        skin, hair, shirt, (bg_top, bg_bottom) = _palette(seed_text, [(255, 224, 200), (241, 194, 160), (198, 150, 110), (141, 100, 70)])
        S = 512
        img = Image.new("RGB", (S, S), bg_top)
        d = ImageDraw.Draw(img)
        for y in range(S):
            t = y / S
            d.line([(0, y), (S, y)], fill=tuple(int(bg_top[i] * (1 - t) + bg_bottom[i] * t) for i in range(3)))
        d.ellipse((60, 380, 452, 760), fill=shirt)                      # shoulders
        d.rectangle((216, 330, 296, 420), fill=tuple(int(c * 0.92) for c in skin))  # neck
        d.ellipse((150, 70, 362, 190), fill=hair)                        # back hair
        d.ellipse((156, 100, 356, 360), fill=skin)                       # head
        d.pieslice((150, 80, 362, 260), 180, 360, fill=hair)             # fringe
        for ex in (213, 299):                                            # eyes + brows
            d.ellipse((ex - 14, 215, ex + 14, 245), fill=(255, 255, 255))
            d.ellipse((ex - 7, 221, ex + 7, 239), fill=(35, 30, 30))
            d.line((ex - 18, 200, ex + 18, 196), fill=hair, width=6)
        d.arc((216, 262, 296, 322), 15, 165, fill=(150, 60, 60), width=6)  # smile
        img.save(dest_path, "JPEG", quality=92)
        return dest_path
    except Exception:
        return None


def _avatar_base(seed_text: str):
    """The static parts of the drawn avatar (background, shoulders, hair, head,
    ears, brows, nose, cheeks) as a 512 px RGB image, plus the palette. Eyes
    and mouth are drawn per frame by generate_avatar_clip."""
    from PIL import Image, ImageDraw

    skin, hair, shirt, (bg_top, bg_bottom) = _palette(seed_text, [(255, 224, 200), (241, 194, 160), (214, 164, 124), (160, 114, 82)])
    S = 512
    img = Image.new("RGB", (S, S), bg_top)
    d = ImageDraw.Draw(img)
    for y in range(S):
        t = y / S
        d.line([(0, y), (S, y)], fill=tuple(int(bg_top[i] * (1 - t) + bg_bottom[i] * t) for i in range(3)))
    shade = tuple(int(c * 0.9) for c in skin)
    d.ellipse((50, 390, 462, 780), fill=shirt)                                  # shoulders
    d.polygon([(226, 400), (286, 400), (256, 445)], fill=tuple(int(c * 0.85) for c in shirt))  # collar
    d.rectangle((216, 320, 296, 420), fill=shade)                              # neck
    d.ellipse((140, 60, 372, 200), fill=hair)                                  # back hair
    d.rectangle((140, 120, 160, 330), fill=hair)
    d.rectangle((352, 120, 372, 330), fill=hair)
    for ex in (146, 366):                                                       # ears
        d.ellipse((ex - 16, 215, ex + 16, 275), fill=skin)
    d.ellipse((156, 100, 356, 365), fill=skin)                                  # head
    d.pieslice((148, 76, 364, 270), 180, 360, fill=hair)                        # fringe
    d.line((256, 262, 248, 290), fill=shade, width=4)                           # nose
    d.arc((240, 280, 272, 298), 20, 160, fill=shade, width=4)
    for cx in (200, 312):                                                       # cheeks
        d.ellipse((cx - 22, 280, cx + 22, 308), fill=(244, 160, 150))
    return img, hair, skin


def generate_avatar_clip(audio_path: str, seed_text: str, work_dir: Path) -> Path | None:
    """Cartoon presenter animated procedurally from the real voiceover: the
    mouth opens with each syllable, the eyes blink, the head sways and nods.
    Drawn with PIL (no model), so unlike lip-syncing a flat illustration it
    never smears or wobbles."""
    try:
        import math
        from PIL import Image, ImageDraw

        env = _audio_envelope(audio_path, REACTIVE_FPS)
        if not env:
            return None
        base, hair, skin = _avatar_base(seed_text)
        S = 512
        out_path = work_dir / f"presenter_avatar_{abs(hash(audio_path)) % 10_000_000}.mp4"
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{S}x{S}",
             "-r", str(REACTIVE_FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", str(out_path)],
            stdin=subprocess.PIPE,
        )
        smooth = 0.0
        for f, e in enumerate(env):
            t = f / REACTIVE_FPS
            smooth = 0.55 * smooth + 0.45 * min(1.0, e * 1.25)   # mouth follows syllables, not flicker
            frame = base.copy()
            d = ImageDraw.Draw(frame)
            blink = (t % 3.4) < 0.14
            for ex in (213, 299):
                if blink:
                    d.line((ex - 15, 236, ex + 15, 236), fill=(35, 30, 30), width=5)
                else:
                    d.ellipse((ex - 15, 218, ex + 15, 252), fill=(255, 255, 255))
                    d.ellipse((ex - 8 + int(2 * math.sin(t * 0.9)), 224, ex + 8 + int(2 * math.sin(t * 0.9)), 246), fill=(35, 30, 30))
                lift = int(4 * smooth)
                d.line((ex - 20, 200 - lift, ex + 20, 196 - lift), fill=hair, width=7)
            mw, mh = 40 + int(14 * smooth), 4 + int(46 * smooth)
            my = 322
            if mh <= 7:
                d.arc((256 - 34, my - 22, 256 + 34, my + 12), 20, 160, fill=(150, 60, 60), width=6)
            else:
                d.ellipse((256 - mw // 2, my - mh // 2, 256 + mw // 2, my + mh // 2), fill=(105, 35, 45))
                d.rectangle((256 - mw // 2 + 8, my - mh // 2 + 2, 256 + mw // 2 - 8, my - mh // 2 + 8), fill=(250, 250, 250))
                d.ellipse((256 - mw // 4, my + mh // 6, 256 + mw // 4, my + mh // 2 - 1), fill=(210, 90, 100))
            angle = 2.0 * math.sin(t * 1.6) + 0.8 * math.sin(t * 0.55)
            moved = frame.rotate(angle, center=(256, 400), resample=Image.BICUBIC,
                                 translate=(int(5 * math.sin(t * 1.1)), int(4 * math.sin(t * 2.2) - 5 * smooth)))
            moved = moved.crop((16, 16, S - 16, S - 16)).resize((S, S), Image.BILINEAR)
            proc.stdin.write(moved.tobytes())
        proc.stdin.close()
        if proc.wait() != 0 or not out_path.exists():
            return None
        return out_path
    except Exception:
        return None


def _photoreal_stock_portrait(dest_path: Path) -> Path | None:
    """When no image-generation service answers, use a clear front-facing
    stock portrait (Pexels licence) so Photoreal still works."""
    try:
        from app.services import photo_cutout

        for item in photo_cutout.search_photos("friendly confident person portrait looking at camera", "portrait", per_page=15):
            img = photo_cutout.download_image(item["url"])
            if img is not None and photo_cutout.face_width_ratio(img) >= 0.2:
                img.save(dest_path, "JPEG", quality=92)
                return dest_path
    except Exception:
        pass
    return None


def generate_presenter_portrait(style: str, dest_path: Path, character: str | None = None) -> Path | None:
    """Called once per assembly (not once per scene) so every scene's
    presenter clip shares the same face. "avatar" is drawn locally and always
    works; "photoreal" tries an image service (image_gen.py), then a clear
    stock portrait, and returns None if neither is available."""
    if style != "photoreal":
        # Cartoon presenter: drawn and animated locally (generate_avatar_clip).
        # Lip-syncing a flat illustration smears the mouth and chin, and an
        # image service would spend the daily quota for a worse result.
        seed = f"{CHARACTER_PREFIX}{character}" if character in CHARACTERS else str(dest_path.parent)
        drawn = _draw_avatar(seed, dest_path)
        if drawn is not None and character in CHARACTERS:
            dest_path.with_suffix(".character").write_text(seed)     # so every scene's clip is drawn with the same look
        return drawn
    prompt = PRESENTER_STYLES.get(style, PRESENTER_STYLES[DEFAULT_PRESENTER_STYLE])
    if image_gen.fetch_image(prompt, 512, 512, dest_path) is not None:
        return dest_path
    return _photoreal_stock_portrait(dest_path)


def generate_presenter_clip(audio_path: str, portrait_path: str, work_dir: Path, style: str = DEFAULT_PRESENTER_STYLE, fast: bool = False) -> Path | None:
    """Animates `portrait_path` lip-synced to `audio_path` (a real slice of
    the project's own voiceover, one scene's worth). Returns a local video
    file path, or None if AI presenters aren't configured (no HF_TOKEN) or
    the best-effort generation failed."""
    if style != "photoreal":
        clip = generate_avatar_clip(audio_path, _seed_for(portrait_path), work_dir)
        return clip or generate_reactive_clip(audio_path, portrait_path, work_dir)
    if PRESENTER_MODE == "wav2lip":
        talking = lipsync.generate_talking_clip(audio_path, portrait_path, work_dir, fast=fast)
        if talking is not None:
            return talking
        return generate_reactive_clip(audio_path, portrait_path, work_dir)
    if PRESENTER_MODE != "lipsync" or not HF_TOKEN:
        return generate_reactive_clip(audio_path, portrait_path, work_dir)
    try:
        from gradio_client import Client, handle_file
    except ImportError:
        return generate_reactive_clip(audio_path, portrait_path, work_dir)

    try:
        # `token`, not `hf_token` — see the matching note in ai_video.py.
        client = Client(HF_PRESENTER_SPACE, token=HF_TOKEN)
        result = client.predict(
            source_image=handle_file(portrait_path),
            driven_audio=handle_file(audio_path),
            preprocess="full" if style == "photoreal" else "crop",
            still_mode=False,
            use_enhancer=style == "photoreal",
            batch_size=1,
            size="256",
            pose_style=0,
            facerender="facevid2vid",
            exp_scale=1,
            use_ref_video=False,
            ref_video=None,
            ref_info="pose",
            use_idle_mode=False,
            length_of_audio=5,
            use_blink=True,
            api_name="/test",
        )
        video_info = result[0] if isinstance(result, (list, tuple)) else result
        clip_path = video_info.get("video") if isinstance(video_info, dict) else video_info
        if not clip_path or not os.path.exists(clip_path):
            return generate_reactive_clip(audio_path, portrait_path, work_dir)
        dest = work_dir / f"presenter_{abs(hash(audio_path)) % 10_000_000}.mp4"
        shutil.copy(clip_path, dest)
        return dest
    except Exception:
        # Any failure collapses to "not available right now": Space asleep,
        # its free CPU tier timing out on this request, its API changed, a
        # network blip, or a generic AppError with no useful detail attached
        # (all observed directly against the live Space).
        return generate_reactive_clip(audio_path, portrait_path, work_dir)


REACTIVE_SIZE = (512, 512)  # a square card: video_assembly overlays it on the scene footage
REACTIVE_FPS = 24


def _audio_envelope(audio_path: str, fps: int) -> "list[float]":
    """Per-video-frame loudness in 0..1, from the real audio (ffmpeg decode to
    16 kHz mono PCM, RMS per frame window, light smoothing)."""
    import numpy as np

    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", audio_path, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True, check=True,
    ).stdout
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if samples.size == 0:
        return []
    hop = 16000 // fps
    n = max(samples.size // hop, 1)
    rms = np.sqrt(np.mean(samples[: n * hop].reshape(n, hop) ** 2, axis=1))
    peak = float(np.percentile(rms, 95)) or 1.0
    env = np.clip(rms / peak, 0, 1)
    smoothed = np.convolve(env, np.ones(3) / 3, mode="same")
    return smoothed.tolist()


def generate_reactive_clip(audio_path: str, portrait_path: str, work_dir: Path) -> Path | None:
    """Voice-reactive avatar clip: blurred portrait backdrop, the portrait
    scaling/bobbing with speech loudness, and an equalizer strip beneath it.
    Pure PIL + numpy + ffmpeg — no model, no network, no quota."""
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageFilter

        env = _audio_envelope(audio_path, REACTIVE_FPS)
        if not env:
            return None
        W, H = REACTIVE_SIZE
        portrait = Image.open(portrait_path).convert("RGB")
        # Some image services stamp a watermark in the bottom strip — crop a
        # centred square from above it.
        pw, ph = portrait.size
        side = min(pw, int(ph * 0.92))
        left = (pw - side) // 2
        portrait = portrait.crop((left, 0, left + side, side)).resize((W + 80, H + 80), Image.LANCZOS)
        out_path = work_dir / f"presenter_reactive_{abs(hash(audio_path)) % 10_000_000}.mp4"
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(REACTIVE_FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", str(out_path)],
            stdin=subprocess.PIPE,
        )
        import math

        bars = 9
        for f, e in enumerate(env):
            t = f / REACTIVE_FPS
            zoom = 1.0 + 0.06 * e                       # lean in on loud words
            cw, ch = int((W) / zoom), int((H) / zoom)
            cx = (W + 80) // 2 + int(10 * math.sin(t * 1.3))   # slow sway
            cy = (H + 80) // 2 + int(8 * math.sin(t * 2.1) - 10 * e)
            frame = portrait.crop((cx - cw // 2, cy - ch // 2, cx - cw // 2 + cw, cy - ch // 2 + ch)).resize((W, H), Image.BILINEAR)
            d = ImageDraw.Draw(frame)
            for b in range(bars):
                h = int(6 + 46 * e * (0.35 + 0.65 * abs(math.sin(f * 0.45 + b * 1.7))))
                x = W // 2 - bars * 14 + b * 28
                d.rounded_rectangle((x, H - 18 - h, x + 16, H - 18), radius=8, fill=(255, 210, 63))
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait() != 0 or not out_path.exists():
            return None
        return out_path
    except Exception:
        return None
