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
visual_effects.py; this file now only concatenates static-color scene clips,
which write out in well under a second per scene.

No stock-footage/avatar library exists yet (that's Module 11's asset
library) — scenes are solid-color backgrounds cycling through the Clipify
brand palette. Swapping in real stock footage later only means changing
where `_scene_clip()` sources its background, not the pipeline shape.
"""
import os
from pathlib import Path

from moviepy import ColorClip, AudioFileClip, concatenate_videoclips

from app.services.video_editing import Scene

# Amber/near-black brand palette (matches frontend/src/index.css), cycled per scene.
BACKGROUND_COLORS = [
    (10, 10, 10),     # near-black
    (245, 158, 11),   # amber (primary)
    (16, 24, 20),      # deep green-black
    (40, 26, 6),       # warm dark brown
]

FRAME_SIZE = (1080, 1920)  # 9:16 — matches visual_effects.py's aspect crop target


def _scene_clip(scene: Scene, index: int):
    duration = max(scene.end - scene.start, 0.5)
    color = BACKGROUND_COLORS[index % len(BACKGROUND_COLORS)]
    return ColorClip(size=FRAME_SIZE, color=color, duration=duration)


def assemble_scenes(scenes: list[Scene], voiceover_path: str, output_path: str) -> str:
    if not scenes:
        raise ValueError("No scenes to assemble")

    clips = [_scene_clip(s, i) for i, s in enumerate(scenes)]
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
    return output_path
