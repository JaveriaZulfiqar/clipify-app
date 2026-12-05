"""Fast scene building with FFmpeg only (no MoviePy).

The MoviePy route opened every stock clip, resized and cropped it frame by frame in Python, then encoded it with libx264's slow
default preset: measured 12 s per 5-second scene on the 2-CPU server, 162 s of a 348 s render. One FFmpeg command does the same
cover-crop, trim and loop in C and encodes with a fast preset: about 2 s per scene.

Every scene file is written with identical settings (size, frame rate, pixel format, codec) so they can be joined by stream copy.
The scene files are only an intermediate: the one real quality encode happens once, at the end (encode.py).
"""
import random
import subprocess
import threading
from pathlib import Path

import numpy as np

from app.services import stock_footage

FRAME_SIZE = (1080, 1920)   # 9:16, same as video_assembly.FRAME_SIZE
FPS = 24
# Intermediate: cheap to encode, high quality so the final encode does not stack visible loss on top of it.
SCENE_ENCODE = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]


def probe_duration(path: str | Path, ffprobe: str = "ffprobe") -> float | None:
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        return float(out)
    except Exception:  # noqa: BLE001
        return None


def _gray_frame(path: str | Path, at: float, ffmpeg: str) -> np.ndarray | None:
    """One small greyscale frame at `at` seconds, or None when it cannot be read."""
    try:
        r = subprocess.run(
            # -noaccurate_seek jumps to the nearest keyframe instead of decoding up to the exact time: plenty for "is it black?"
            # and ~20x faster on 1080p footage.
            [ffmpeg, "-v", "error", "-noaccurate_seek", "-ss", f"{max(at, 0):.3f}", "-i", str(path), "-frames:v", "1",
             "-vf", "scale=96:-2", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            capture_output=True, timeout=30,
        )
        if r.returncode != 0 or not r.stdout:
            return None
        return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32)
    except Exception:  # noqa: BLE001
        return None


def _verdict(frames: list) -> str | None:
    if max(float(np.mean(f)) for f in frames) < 14:
        return "black"
    if all(float(np.std(f)) < 3 for f in frames):
        return "blank"
    return None


def frame_problem(path: str | Path, start: float, duration: float, ffmpeg: str = "ffmpeg") -> str | None:
    """'black' / 'blank' when the part of the clip that will be used shows an unusable picture, else None.

    The rule is the one consistency.frame_problem uses on three sampled frames: black only if every sample is dark, blank only if
    every sample is flat. So one good frame already settles it, and the common case needs a single read (each read costs about
    0.6 s on the 2-CPU server). The other two frames are looked at only when the middle one looks bad."""
    mid = _gray_frame(path, start + duration / 2, ffmpeg)
    if mid is None:
        return None                       # a check must never fail a render
    if _verdict([mid]) is None:
        return None
    frames = [mid] + [f for f in (_gray_frame(path, start + t, ffmpeg) for t in (0.1, max(duration - 0.2, 0.1))) if f is not None]
    return _verdict(frames)


def cover_filter(size: tuple[int, int] = FRAME_SIZE) -> str:
    w, h = size
    return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={FPS}"


ZOOM_AMOUNT = 0.06   # the picture grows 6 % over the scene: noticeable as movement, never as a crop


def zoom_filter(duration: float) -> str:
    """A slow push-in that starts at 1.00x and reaches 1.06x at the end of THIS scene, centred. Applied per scene because
    FFmpeg's zoompan writes wrong timestamps when it runs across a long joined video (see visual_effects.build_visual_filter)."""
    frames = max(int(round(duration * FPS)), 1)
    w, h = FRAME_SIZE
    return (f"zoompan=z='1+{ZOOM_AMOUNT}*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={FPS}")


def frame_count(duration: float) -> int:
    """Whole frames for `duration` seconds. Every scene file is written with exactly this many frames: "-t" alone rounds UP to
    the next frame, which made each scene up to one frame (0.04 s) too long; over 30 scenes the picture ended up half a second
    behind the voice and the captions."""
    return max(int(round(duration * FPS)), 1)


def render_stock_scene(src: str | Path, start: float, duration: float, dst: str | Path, ffmpeg: str = "ffmpeg",
                       zoom: bool = False, grade: str = "") -> None:
    """Cover-crops `duration` seconds of `src` (from `start`, looping when the clip is shorter) into a 1080x1920 scene file,
    with a slow push-in when `zoom` is on and the colour/clarity filters (`grade`) applied. Grading per scene is equal to grading
    the joined video (every filter works on one frame at a time) and runs in parallel with the other scenes."""
    vf = cover_filter() + ("," + zoom_filter(duration) if zoom else "") + ("," + grade if grade else "")
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-stream_loop", "-1", "-ss", f"{max(start, 0):.3f}", "-i", str(src),
         "-vf", vf, "-frames:v", str(frame_count(duration)), *SCENE_ENCODE, str(dst)],
        check=True, capture_output=True,
    )


def render_color_scene(color: tuple[int, int, int], duration: float, dst: str | Path, ffmpeg: str = "ffmpeg") -> None:
    """Solid brand-colour scene, used when no stock clip is available."""
    w, h = FRAME_SIZE
    hex_color = "0x%02x%02x%02x" % tuple(color)
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={hex_color}:s={w}x{h}:r={FPS}:d={duration + 1:.3f}",
         "-vf", "setsar=1", "-frames:v", str(frame_count(duration)), *SCENE_ENCODE, str(dst)],
        check=True, capture_output=True,
    )


def render_image_scene(card: str | Path, duration: float, dst: str | Path, ffmpeg: str = "ffmpeg", zoom: bool = True,
                       grade: str = "") -> None:
    """A still 1080x1920 picture (a real photo of the person or place the scene names, already laid out by named_images.py)
    shown for `duration` seconds. A slow push-in is always on for a still, or it reads as a frozen video."""
    # format=yuv420p: a JPEG photo decodes as full-range yuvj420p, which some players show wrongly (the final check flagged it).
    vf = "setsar=1,fps=%d" % FPS + "," + zoom_filter(duration) + ("," + grade if grade else "") + ",scale=out_range=tv,format=yuv420p"
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(card),
         "-vf", vf, "-frames:v", str(frame_count(duration)), *SCENE_ENCODE, str(dst)],
        check=True, capture_output=True,
    )


def make_scene(i: int, duration: float, candidates: list, wd: Path, claimed: set, lock: threading.Lock, zoom: bool, grade: str,
               ffmpeg: str, colors: list, photo: str | Path | None = None) -> tuple[Path, str | None, str]:
    """Picks, downloads, checks and encodes one scene. Returns (scene file, stock id, "photo" | "stock" | "color"). A clip is
    reserved the moment it is chosen, so two scenes encoding at the same time never take the same one while others are still unused.
    `photo`: a real picture of the person or place this scene names; used first, stock footage is the fallback."""
    wd = Path(wd)
    dst = wd / f"scene_{i:03d}.mp4"
    if photo:
        try:
            render_image_scene(photo, duration, dst, ffmpeg, grade=grade)
            return dst, None, "photo"
        except Exception:  # noqa: BLE001  (fall back to footage)
            pass
    tried: set[str] = set()
    while True:
        with lock:
            order = stock_footage.prefer_unused(candidates, tried, claimed)
            cand = order[0] if order else None
            if cand is not None:
                claimed.add(cand["id"])
        if cand is None:
            break
        tried.add(cand["id"])
        try:
            src = wd / f"stock_{cand['id']}.mp4"
            if not src.exists():
                stock_footage.download_video_cached(cand["id"], cand["link"], str(src))
            clip_len = probe_duration(src) or 0.0
            start = random.uniform(0, clip_len - duration) if clip_len > duration else 0.0
            if frame_problem(src, start, duration, ffmpeg) is not None:
                continue
            render_stock_scene(src, start, duration, dst, ffmpeg, zoom=zoom, grade=grade)
            return dst, cand["id"], "stock"
        except Exception:  # noqa: BLE001
            continue
    render_color_scene(colors[i % len(colors)], duration, dst, ffmpeg)
    return dst, None, "color"
