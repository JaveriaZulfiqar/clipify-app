"""MoviePy scene composition — orchestrates background scenes for a faceless
reel (Module 5 FE-1/FE-3), matched to the pacing plan from video_editing.py.
Captions, color grading, AND the zoom-for-movement effect are deliberately
NOT done here — they're a single FFmpeg pass in visual_effects.py (MoviePy
for orchestration, direct FFmpeg for anything performance-sensitive — see
the Phase 2 plan).

The zoom effect started out here as a per-frame MoviePy `vfx.Resize(lambda
t: ...)` callback, which the Phase 2 load test measured at ~317s of a 460s
total render for a 36s clip — MoviePy invoking a Python function per frame
to compute a resize factor is exactly the "performance-sensitive" case the
plan says belongs in FFmpeg instead. Moved to an FFmpeg `zoompan` filter in
visual_effects.py; this file now only concatenates scene clips.

Each scene's background is a free Pexels stock clip matched to that scene's
spoken words (stock_footage.py), falling back to a solid brand-color card
when no key is configured, nothing matched, or the download failed — stock
footage is a quality improvement over the original solid-color placeholder,
not a hard dependency the render can fail on.
"""
import os
import random
import tempfile
from pathlib import Path

from moviepy import ColorClip, VideoFileClip, AudioFileClip, concatenate_videoclips
from moviepy.video.fx import Loop

from app.services import stock_footage
from app.services.video_editing import Scene

# Amber/near-black brand palette (matches frontend/src/index.css), cycled per
# scene as the fallback when no stock clip is available for it.
BACKGROUND_COLORS = [
    (10, 10, 10),     # near-black
    (245, 158, 11),   # amber (primary)
    (16, 24, 20),      # deep green-black
    (40, 26, 6),       # warm dark brown
]

FRAME_SIZE = (1080, 1920)  # 9:16 — matches visual_effects.py's aspect crop target


def _scene_text(scene: Scene) -> str:
    return " ".join(w.word for w in scene.words)


def _fit_vertical(clip):
    """Scale-to-cover + center-crop to FRAME_SIZE — stock footage is usually
    landscape or a different aspect ratio than the 9:16 reel, so this fills
    the frame the same way a phone camera app's "cover" mode would, rather
    than letterboxing or stretching."""
    w, h = clip.size
    target_w, target_h = FRAME_SIZE
    scale = max(target_w / w, target_h / h)
    clip = clip.resized(scale)
    w2, h2 = clip.size
    return clip.cropped(x1=(w2 - target_w) / 2, y1=(h2 - target_h) / 2, width=target_w, height=target_h)


def _stock_clip(scene: Scene, duration: float, work_dir: Path):
    """Returns a ready-to-use VideoFileClip trimmed/looped to `duration`, or
    None if stock footage isn't available for this scene (missing API key,
    no search results, or a download/decode failure)."""
    url = stock_footage.search_video(_scene_text(scene))
    if not url:
        return None
    try:
        dest = work_dir / f"stock_{abs(hash(url)) % 10_000_000}.mp4"
        if not dest.exists():
            stock_footage.download_video(url, str(dest))
        clip = VideoFileClip(str(dest)).without_audio()
        clip = _fit_vertical(clip)
        if clip.duration >= duration:
            max_start = clip.duration - duration
            start = random.uniform(0, max_start) if max_start > 0 else 0
            clip = clip.subclipped(start, start + duration)
        else:
            clip = clip.with_effects([Loop(duration=duration)])
        return clip.with_duration(duration)
    except Exception:
        return None


def _scene_clip(scene: Scene, index: int, work_dir: Path):
    duration = max(scene.end - scene.start, 0.5)
    stock = _stock_clip(scene, duration, work_dir)
    if stock is not None:
        return stock
    color = BACKGROUND_COLORS[index % len(BACKGROUND_COLORS)]
    return ColorClip(size=FRAME_SIZE, color=color, duration=duration)


def assemble_scenes(scenes: list[Scene], voiceover_path: str, output_path: str, work_dir: str | None = None) -> str:
    if not scenes:
        raise ValueError("No scenes to assemble")

    wd = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="clipify_stock_"))
    wd.mkdir(parents=True, exist_ok=True)

    clips = [_scene_clip(s, i, wd) for i, s in enumerate(scenes)]
    video = concatenate_videoclips(clips, method="compose")

    audio = AudioFileClip(voiceover_path)
    video = video.with_audio(audio).with_duration(audio.duration)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    video.write_videofile(
        output_path,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        threads=os.cpu_count() or 2,
        logger=None,
    )
    video.close()
    audio.close()
    for c in clips:
        try:
            c.close()
        except Exception:
            pass
    return output_path
