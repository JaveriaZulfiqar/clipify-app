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

Scenes are rendered to disk one at a time and joined with FFmpeg's concat
demuxer rather than building every scene as a MoviePy clip up front and
handing the whole list to concatenate_videoclips. Storytelling-style scripts
routinely produce 20-30+ scenes (5s target scene length); each stock clip is
a live ffmpeg subprocess reader with its own decode buffers the moment it's
opened, regardless of concatenation method, so having them all open at once
scales worker memory with scene count — confirmed via dmesg as the cause of
OOM kills on an 8GB box (see task_failure handling in celery_app.py, added
alongside this fix). One scene open at a time keeps peak memory roughly flat
regardless of how many scenes a script produces.
"""
import os
import random
import shutil
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from moviepy import ColorClip, VideoFileClip
from moviepy.video.fx import Loop

from app.services import ai_video, clip_rerank, consistency, named_images, presenter, scene_render, stock_footage, transitions
from app.services import sfx as sfx_service
from app.services.video_editing import Scene, scene_text as _scene_text

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

# Amber/near-black brand palette (matches frontend/src/index.css), cycled per
# scene as the fallback when no stock clip is available for it.
BACKGROUND_COLORS = [
    (10, 10, 10),     # near-black
    (245, 158, 11),   # amber (primary)
    (16, 24, 20),      # deep green-black
    (40, 26, 6),       # warm dark brown
]

FRAME_SIZE = (1080, 1920)  # 9:16 — matches visual_effects.py's aspect crop target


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


def _fit_to_duration(path: Path, duration: float, random_start: bool = True) -> VideoFileClip:
    """Loads a downloaded/generated clip, crops it to fill FRAME_SIZE, and
    trims or loops it to exactly `duration` — the shared finishing step for
    both Pexels stock and AI-generated clips, which arrive at whatever raw
    resolution/length their source gives, never already scene-shaped."""
    clip = VideoFileClip(str(path)).without_audio()
    clip = _fit_vertical(clip)
    if clip.duration >= duration:
        max_start = clip.duration - duration
        start = random.uniform(0, max_start) if (max_start > 0 and random_start) else 0
        clip = clip.subclipped(start, start + duration)
    else:
        clip = clip.with_effects([Loop(duration=duration)])
    return clip.with_duration(duration)


def _stock_candidates(text: str, query: str | None) -> list[dict]:
    """Stock clips for a scene, best first: the planned query's results, then (re-ranked) the scene's own words."""
    candidates = stock_footage.find_videos(query) if query else []
    if clip_rerank.enabled():
        # The same pool the human-rated benchmark used: the planned query's results plus the scene's own words' results.
        seen = {c["id"] for c in candidates}
        candidates += [c for c in stock_footage.find_videos(text) if c["id"] not in seen]
        candidates = clip_rerank.rerank(text, candidates)
    elif not candidates:
        candidates = stock_footage.find_videos(text)
    return candidates


def generate_segment_clip(
    text: str, duration: float, work_dir: Path, index: int = 0, ai_video_enabled: bool = False,
    skip_ids: set[str] | None = None, ai_text: str | None = None, query: str | None = None,
    avoid_ids: set[str] | None = None,
):
    """The AI-video -> Pexels stock -> solid-color fallback chain, keyed off
    plain text instead of a Scene object. `_scene_clip` (below) is the
    assembly-time caller; `regenerate_scene` (tasks.py) is the other one —
    it redoes a single already-assembled scene's visuals later, once the
    original Scene/word-timing object no longer exists, using only the
    scene's persisted text.

    `skip_ids`: stock clips that must not be picked again (the one being
    replaced, and ones already tried). `query`: a ready-made stock search
    (from scene_plan.py); the scene's own words are the fallback when it
    finds nothing. A chosen clip whose sampled frames are black or blank is
    skipped. The returned clip carries `stock_id` (the Pexels id, or None) and
    `source` ("ai" | "stock" | "color") so callers can record what was used."""
    if ai_video_enabled:
        clip_path = ai_video.generate_ai_clip(ai_text or text, duration, work_dir)
        if clip_path is not None:
            try:
                clip = _fit_to_duration(clip_path, duration)
                if consistency.frame_problem(clip) is None:
                    clip.stock_id = None
                    clip.source = "ai"
                    return clip
                clip.close()
            except Exception:
                pass
    skip = skip_ids or set()
    candidates = _stock_candidates(text, query)
    # `avoid_ids`: clips already used earlier in this video — preferred last, so one clip does not appear twice when a
    # fresh alternative exists.
    for cand in stock_footage.prefer_unused(candidates, skip, avoid_ids or set()):
        try:
            dest = work_dir / f"stock_{cand['id']}.mp4"
            if not dest.exists():
                stock_footage.download_video(cand["link"], str(dest))
            clip = _fit_to_duration(dest, duration)
            if consistency.frame_problem(clip) is not None:
                clip.close()
                continue
            clip.stock_id = cand["id"]
            clip.source = "stock"
            return clip
        except Exception:
            continue
    color = BACKGROUND_COLORS[index % len(BACKGROUND_COLORS)]
    clip = ColorClip(size=FRAME_SIZE, color=color, duration=duration)
    clip.stock_id = None
    clip.source = "color"
    return clip


PRESENTER_CARD = 460  # px, square talking-head card


def _presenter_card(scene: Scene, work_dir: Path, portrait_path: str, voiceover_path: str, presenter_style: str, fast: bool = False):
    """Slices out this scene's own moment of the real voiceover and animates
    the shared portrait to it (lip-synced when it can be, voice-reactive
    otherwise). Returns the card video's path, or None (never raises) so the
    scene just keeps its footage on any failure."""
    slice_path = work_dir / f"presenter_audio_{abs(hash((scene.start, scene.end))) % 10_000_000}.mp3"
    try:
        subprocess.run(
            [FFMPEG, "-y", "-i", voiceover_path, "-ss", f"{scene.start:.3f}", "-to", f"{scene.end:.3f}",
             "-c:a", "libmp3lame", str(slice_path)],
            check=True, capture_output=True,
        )
    except Exception:
        return None
    return presenter.generate_presenter_clip(str(slice_path), portrait_path, work_dir, presenter_style, fast=fast)


def _overlay_presenter(background, card_path: Path, duration: float, slot: str):
    """Picture-in-picture: the presenter in a rounded card with a white edge
    and shadow over this scene's footage, so the background still changes
    every cut. `slot` is where it sits ("top" or "bottom") — opposite the
    captions so the two never collide."""
    import numpy as np
    from moviepy import CompositeVideoClip, ImageClip
    from PIL import Image, ImageDraw, ImageFilter

    size, pad = PRESENTER_CARD, 12
    card = VideoFileClip(str(card_path)).without_audio().resized((size, size))
    card = card.with_effects([Loop(duration=duration)]) if card.duration < duration else card.subclipped(0, duration)
    card = card.with_duration(duration)
    radius = size // 6
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    card = card.with_mask(ImageClip(np.asarray(mask, dtype=np.float32) / 255.0, is_mask=True).with_duration(duration))

    box = size + 2 * pad
    frame_img = Image.new("RGBA", (box + 60, box + 60), (0, 0, 0, 0))
    shadow = Image.new("RGBA", frame_img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((30, 40, 30 + box, 40 + box), radius=radius + pad, fill=(0, 0, 0, 150))
    frame_img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    ImageDraw.Draw(frame_img).rounded_rectangle((30, 30, 30 + box, 30 + box), radius=radius + pad, fill=(255, 255, 255, 255))
    frame_clip = ImageClip(np.asarray(frame_img)).with_duration(duration)

    w, h = FRAME_SIZE
    x = w - size - 48
    y = 150 if slot == "top" else h - size - 330
    return CompositeVideoClip(
        [background, frame_clip.with_position((x - pad - 30, y - pad - 30)), card.with_position((x, y))], size=FRAME_SIZE,
    ).with_duration(duration)


def _scene_clip(
    scene: Scene, index: int, work_dir: Path, ai_video_enabled: bool = False,
    presenter_style: str | None = None, presenter_portrait_path: str | None = None, voiceover_path: str | None = None,
    presenter_slot: str = "top", presenter_fast: bool = False, visual: dict | None = None,
    avoid_ids: set[str] | None = None, extend: float = 0.0,
):
    duration = max(scene.end - scene.start, 0.5) + extend
    visual = visual or {}
    background = generate_segment_clip(
        _scene_text(scene), duration, work_dir, index, ai_video_enabled,
        ai_text=visual.get("image"), query=visual.get("query"), avoid_ids=avoid_ids,
    )
    if presenter_style and presenter_portrait_path and voiceover_path:
        card = _presenter_card(scene, work_dir, presenter_portrait_path, voiceover_path, presenter_style, fast=presenter_fast)
        if card is not None:
            try:
                combined = _overlay_presenter(background, card, duration, presenter_slot)
                combined.stock_id = getattr(background, "stock_id", None)
                combined.source = getattr(background, "source", None)
                return combined
            except Exception:
                pass
    return background


def _prefetch_candidates(text: str, query: str | None, wd: Path) -> list[dict]:
    """Runs in a worker thread: finds a scene's stock clips and downloads the two likeliest (from the shared clip cache when they
    were fetched before), so the network wait of every scene overlaps with the encoding of the others."""
    candidates = _stock_candidates(text, query)
    for cand in candidates[:2]:
        try:
            dest = wd / f"stock_{cand['id']}.mp4"
            if not dest.exists():
                stock_footage.download_video_cached(cand["id"], cand["link"], str(dest))
        except Exception:  # noqa: BLE001  (the build step downloads again and falls back)
            pass
    return candidates


MAX_PHOTO_SCENES = 3


def photo_slots(subjects: list) -> list[int]:
    """Which scenes may show a real photo. Real photos are stills, so they are a seasoning, not the meal: at most a quarter of
    the scenes (and never more than 3), never the opening scene (the hook needs motion), and never two in a row. Everything
    else stays moving stock footage. (A 12-scene video about Fawad Khan once came out as 8 zooming stills and 4 clips.)"""
    n = len(subjects)
    budget = min(MAX_PHOTO_SCENES, max(1, n // 4)) if n else 0
    named = [i for i, s in enumerate(subjects) if s and i > 0]
    if not named or not budget:
        return []
    gap = max(2, n // (budget + 1))
    chosen: list[int] = []
    for i in named:
        if len(chosen) >= budget:
            break
        if not chosen or i - chosen[-1] >= gap:
            chosen.append(i)
    # Too few spread-out ones: fill with any non-adjacent named scene.
    for i in named:
        if len(chosen) >= budget:
            break
        if i not in chosen and all(abs(i - c) > 1 for c in chosen):
            chosen.append(i)
    return sorted(chosen)


def photo_for_scene(i: int, subjects: list, photo_jobs: dict, slots: list[int] | None = None):
    """The real photo scene i shows, or None (moving stock footage). Only scenes in photo_slots() get one; a subject's photos
    take turns across its chosen scenes."""
    slots = photo_slots(subjects) if slots is None else slots
    if i not in slots:
        return None
    s = subjects[i]
    if not s or s not in photo_jobs:
        return None
    try:
        pics = photo_jobs[s].result(timeout=40)
    except Exception:  # noqa: BLE001
        return None
    if not pics:
        return None
    k = sum(1 for j in slots if j < i and subjects[j] == s)
    return pics[k % len(pics)]


def render_workers() -> int:
    """How many scenes are encoded at once. Each FFmpeg already uses several threads, so a small number is enough to keep every
    core busy while other scenes wait for their download; RENDER_SCENE_WORKERS overrides."""
    try:
        return max(1, int(os.getenv("RENDER_SCENE_WORKERS", "")))
    except ValueError:
        return max(2, min(4, (os.cpu_count() or 2)))


def uses_fast_path(ai_video_enabled: bool, presenter_style: str | None, presenter_portrait_path: str | None, voiceover_path: str | None) -> bool:
    """Scenes are built with FFmpeg alone unless AI-generated video scenes are on (those still go through MoviePy). A presenter no
    longer forces the slow route: it is made once for the whole voice and laid over the joined video (overlay_presenter)."""
    return not ai_video_enabled


def frame_cuts(scenes: list[Scene], fps: int = scene_render.FPS) -> list[int]:
    """The frame each scene starts on, plus the last frame: [0, c1, c2, ..., end].

    Each cut is the start of that scene's first word rounded to the nearest frame, measured from the start of the voice, so
    rounding never accumulates from scene to scene. The first scene starts at frame 0 (not at the first word, which made every
    cut late by the voice's lead-in silence)."""
    cuts = [0]
    for sc in scenes[1:]:
        cuts.append(max(int(round(sc.start * fps)), cuts[-1] + 1))
    cuts.append(max(int(round(scenes[-1].end * fps)), cuts[-1] + 1))
    return cuts


PRESENTER_MARGIN = 48


def _presenter_frame_images(wd: Path) -> tuple[Path, Path]:
    """The white rounded card edge with its soft shadow, and the rounded mask for the talking head (both PNG)."""
    from PIL import Image, ImageDraw, ImageFilter

    size, pad = PRESENTER_CARD, 12
    radius = size // 6
    box = size + 2 * pad
    frame_img = Image.new("RGBA", (box + 60, box + 60), (0, 0, 0, 0))
    shadow = Image.new("RGBA", frame_img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((30, 40, 30 + box, 40 + box), radius=radius + pad, fill=(0, 0, 0, 150))
    frame_img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    ImageDraw.Draw(frame_img).rounded_rectangle((30, 30, 30 + box, 30 + box), radius=radius + pad, fill=(255, 255, 255, 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    frame_path, mask_path = wd / "presenter_frame.png", wd / "presenter_mask.png"
    frame_img.save(frame_path)
    mask.save(mask_path)
    return frame_path, mask_path


def overlay_presenter_command(joined: str, card: str, frame_png: str, mask_png: str, out: str, slot: str,
                              ffmpeg: str = "ffmpeg") -> list[str]:
    """One FFmpeg pass that lays the talking-head card (made once for the whole voice) over the joined scenes. The card starts at
    0 s like the voice, so the lips stay on the words for the whole video."""
    size, pad = PRESENTER_CARD, 12
    w, h = FRAME_SIZE
    x = w - size - PRESENTER_MARGIN
    y = 150 if slot == "top" else h - size - 330
    graph = (
        f"[1:v]scale={size}:{size},setsar=1,fps={scene_render.FPS},format=rgba[cv];"
        f"[3:v]scale={size}:{size},format=gray[mk];[cv][mk]alphamerge[card];"
        f"[0:v][2:v]overlay=x={x - pad - 30}:y={y - pad - 30}:shortest=1[b];"
        f"[b][card]overlay=x={x}:y={y}:shortest=1:eof_action=pass,format=yuv420p[v]"
    )
    return [ffmpeg, "-y", "-v", "error", "-i", joined, "-i", card, "-loop", "1", "-i", frame_png, "-loop", "1", "-i", mask_png,
            "-filter_complex", graph, "-map", "[v]", *scene_render.SCENE_ENCODE, out]


def overlay_presenter(joined: Path, card: Path, wd: Path, slot: str) -> Path | None:
    """The joined video with the presenter on it, or None (never raises) so the video just keeps its footage."""
    try:
        frame_png, mask_png = _presenter_frame_images(wd)
        out = wd / "joined_presenter.mp4"
        subprocess.run(overlay_presenter_command(str(joined), str(card), str(frame_png), str(mask_png), str(out), slot, FFMPEG),
                       check=True, capture_output=True)
        return out
    except Exception:  # noqa: BLE001
        return None


def _build_scenes_fast(scenes, wd: Path, visuals, slots, fade: float, scene_paths: list, used_stock: set,
                       stock_ids_out, sources_out, on_progress, zoom: bool = False, grade: str = "") -> None:
    """One FFmpeg command per scene. Footage lookups and downloads run in one pool and the scene encodes in another, all scenes at
    once, so the video is limited by the slowest resource (CPU, or the network on a slow day) rather than by the sum of all steps."""
    fetch_pool = ThreadPoolExecutor(max_workers=4)
    render_pool = ThreadPoolExecutor(max_workers=render_workers())
    lock = threading.Lock()
    done = 0
    try:
        fetches = [
            fetch_pool.submit(_prefetch_candidates, _scene_text(sc), (visuals[i] if visuals and i < len(visuals) else {}).get("query"), wd)
            for i, sc in enumerate(scenes)
        ]
        # Scenes about a named, real person or place show real photos of it (named_images.py) instead of stock strangers.
        subjects = [(visuals[i] if visuals and i < len(visuals) else {}).get("subject") for i in range(len(scenes))]
        chosen_photos = photo_slots(subjects)
        photo_jobs = {s: fetch_pool.submit(named_images.pictures_for, s, wd) for s in {subjects[i] for i in chosen_photos}}

        def work(i: int):
            duration = slots[i] + (fade if i < len(scenes) - 1 else 0.0)   # the tail that the next scene fades in over
            try:
                candidates = fetches[i].result(timeout=120)
            except Exception:  # noqa: BLE001
                candidates = []
            return scene_render.make_scene(i, duration, candidates, wd, used_stock, lock, zoom, grade, FFMPEG, BACKGROUND_COLORS,
                                           photo=photo_for_scene(i, subjects, photo_jobs, chosen_photos))

        jobs = [render_pool.submit(work, i) for i in range(len(scenes))]
        for i, job in enumerate(jobs):
            dst, stock_id, source = job.result()
            if stock_ids_out is not None:
                stock_ids_out.append(stock_id)
            if sources_out is not None:
                sources_out.append(source)
            scene_paths.append(dst)
            done += 1
            if on_progress:
                on_progress(done, len(scenes))
    finally:
        fetch_pool.shutdown(wait=False, cancel_futures=True)
        render_pool.shutdown(wait=False, cancel_futures=True)


def assemble_scenes(
    scenes: list[Scene], voiceover_path: str, output_path: str,
    work_dir: str | None = None, on_progress=None, ai_video_enabled: bool = False,
    presenter_style: str | None = None, presenter_portrait_path: str | None = None,
    presenter_slot: str = "top", stock_ids_out: list | None = None, presenter_fast: bool = False,
    visuals: list | None = None, sources_out: list | None = None,
    transition: str = "none", sfx: str = "none", sfx_volume: int = 50, zoom: bool = False, grade: str = "",
    presenter_audio: str | None = None,
) -> str:
    """`on_progress`, if given, is called as on_progress(index, total) after
    each scene finishes rendering — the one part of assembly slow enough
    (and long enough per-item) to be worth reporting mid-loop rather than
    just once before/after, for a live pipeline-status broadcast."""
    if not scenes:
        raise ValueError("No scenes to assemble")

    wd = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="clipify_stock_"))
    wd.mkdir(parents=True, exist_ok=True)

    scene_paths: list[Path] = []
    used_stock: set[str] = set()
    fade = transitions.FADE_SECONDS if (transition == "crossfade" and len(scenes) > 1) else 0.0
    cuts = frame_cuts(scenes)
    fps = scene_render.FPS
    slots = [(cuts[i + 1] - cuts[i]) / fps for i in range(len(scenes))]   # each scene's slot, without the cross-fade tail
    # Plain footage scenes are built with FFmpeg alone; the MoviePy route below stays for the presenter and AI-video scenes. Only
    # the fast route applies `grade` per scene: the caller must grade the finished video itself when this returns False first
    # (see uses_fast_path).
    use_fast = uses_fast_path(ai_video_enabled, presenter_style, presenter_portrait_path, voiceover_path)
    card_future = None
    if use_fast:
        presenter_pool = ThreadPoolExecutor(max_workers=1)
        if presenter_style and presenter_portrait_path and voiceover_path:
            # The talking head is made ONCE for the whole voice, while the scenes are being built (it used to be made scene by
            # scene and composited in MoviePy, about two minutes slower). `presenter_audio`: the voice without music if there is one.
            card_future = presenter_pool.submit(presenter.generate_presenter_clip, presenter_audio or voiceover_path,
                                                presenter_portrait_path, wd, presenter_style, presenter_fast)
        presenter_pool.shutdown(wait=False)
        _build_scenes_fast(scenes, wd, visuals, slots, fade, scene_paths, used_stock, stock_ids_out, sources_out, on_progress, zoom, grade)
    else:
        for i, s in enumerate(scenes):
            clip = _scene_clip(
                s, i, wd, ai_video_enabled=ai_video_enabled,
                presenter_style=presenter_style, presenter_portrait_path=presenter_portrait_path, voiceover_path=voiceover_path,
                presenter_slot=presenter_slot, presenter_fast=presenter_fast,
                visual=visuals[i] if visuals and i < len(visuals) else None, avoid_ids=used_stock,
                extend=fade if i < len(scenes) - 1 else 0.0,            # the tail that the next scene fades in over
            )
            if getattr(clip, "stock_id", None):
                used_stock.add(clip.stock_id)
            if stock_ids_out is not None:
                stock_ids_out.append(getattr(clip, "stock_id", None))
            if sources_out is not None:
                sources_out.append(getattr(clip, "source", None))
            scene_path = wd / f"scene_{i:03d}.mp4"
            clip.write_videofile(
                str(scene_path), fps=24, codec="libx264", audio=False,
                threads=os.cpu_count() or 2, logger=None,
            )
            clip.close()
            scene_paths.append(scene_path)
            if on_progress:
                on_progress(i + 1, len(scenes))

    # Stream-copy concat — every scene file shares the same codec/fps/frame
    # size (all normalized by _fit_vertical/ColorClip to FRAME_SIZE and
    # written with the same encoder settings above), so this is a cheap
    # container-level join, not a re-decode.
    joined_path = wd / "joined.mp4"
    if fade:
        transitions.crossfade_join(scene_paths, slots, fade, str(joined_path), FFMPEG)
    else:
        concat_list = wd / "concat.txt"
        concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in scene_paths))
        subprocess.run(
            [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(joined_path)],
            check=True, capture_output=True,
        )

    if card_future is not None:
        try:
            card = card_future.result(timeout=1800)
        except Exception:  # noqa: BLE001
            card = None
        if card is not None:
            with_presenter = overlay_presenter(joined_path, Path(card), wd, presenter_slot)
            if with_presenter is not None:
                joined_path = with_presenter

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    audio_path = voiceover_path
    if sfx and sfx != "none":
        # A sound effect on every cut, mixed under the voice. If anything goes wrong the plain voice is used, never a failed render.
        mixed = str(wd / "voice_with_sfx.mp3")
        if sfx_service.mix_into_voice(voiceover_path, [c / fps for c in cuts[:-1]], cuts[-1] / fps, sfx, sfx_volume,
                                      mixed, wd, FFMPEG):
            audio_path = mixed
    # Mux the voiceover in a final pass. "-shortest" clamps to the shorter of
    # video/audio — scene boundaries come from this same voiceover's word
    # timings (video_editing.plan_scenes), so the two are already
    # near-identical length; this only trims rounding drift, matching what
    # the previous with_duration(audio.duration) call did.
    subprocess.run(
        [FFMPEG, "-y", "-i", str(joined_path), "-i", audio_path,
         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-shortest", str(output_path)],
        check=True, capture_output=True,
    )
    return output_path


def normalize_clip_for_concat(src_path: str, dst_path: str) -> None:
    """Re-encodes an arbitrary clip (a Brand Kit's intro/outro, unknown
    resolution/codec/fps/audio) to match this pipeline's own output shape so
    it can be concatenated onto the assembled video."""
    subprocess.run(
        [FFMPEG, "-y", "-i", src_path,
         "-vf", f"scale={FRAME_SIZE[0]}:{FRAME_SIZE[1]}:force_original_aspect_ratio=increase,"
                f"crop={FRAME_SIZE[0]}:{FRAME_SIZE[1]},fps=24",
         "-c:v", "libx264", "-preset", "veryfast",
         "-c:a", "aac", "-ar", "44100", "-ac", "2",
         dst_path],
        check=True, capture_output=True,
    )


def splice_clips(parts: list[str], output_path: str) -> None:
    """Concatenates already-normalized clips via the concat *filter* (not
    the stream-copy demuxer used in assemble_scenes above) — tolerant of the
    minor stream-parameter drift real-world uploaded clips tend to have
    even after normalize_clip_for_concat, at the cost of one more re-encode.
    Requires every input to have both a video and an audio stream — a
    soundless intro/outro clip will fail here; callers should catch that and
    fall back to the un-spliced video rather than failing the whole render.
    """
    inputs: list[str] = []
    filter_inputs = []
    for i, p in enumerate(parts):
        inputs += ["-i", p]
        filter_inputs.append(f"[{i}:v][{i}:a]")
    filter_complex = f"{''.join(filter_inputs)}concat=n={len(parts)}:v=1:a=1[outv][outa]"
    subprocess.run(
        [FFMPEG, "-y", *inputs, "-filter_complex", filter_complex,
         "-map", "[outv]", "-map", "[outa]",
         "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", output_path],
        check=True, capture_output=True,
    )
