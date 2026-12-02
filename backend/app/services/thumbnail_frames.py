"""Chooses which moments of a finished video make the best thumbnails.

Instead of three fixed points (15 %, 45 %, 75 %), about 24 frames are sampled across the video and each is scored with plain
image measurements: sharp, well lit, enough contrast, a face of a useful size if there is one, and not a near-copy of a frame
already chosen. The best few, spread apart, become the candidates. This judges picture quality, not meaning: whether the picture is
about the topic is a separate score (thumbnail_relevance.py).
"""
import subprocess

import numpy as np

SAMPLES = 24
SMALL_W, SMALL_H = 160, 284            # 9:16 at a size that is quick to measure
MIN_GAP_FRACTION = 0.12                # chosen frames are at least this far apart (share of the video length)
EDGE_MARGIN = 0.04                     # never the first or last 4 % (fades, end cards)


def frame_score(gray: np.ndarray, faces: list[tuple[int, int, int, int]] | None = None) -> float:
    """0-100 for one small greyscale frame. Hand-set weights, not trained: sharpness 35, contrast 25, lighting 20, face 20."""
    g = gray.astype(np.float32)
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    sharp = min(float(lap.var()) / 400.0, 1.0)
    contrast = min(float(g.std()) / 60.0, 1.0)
    mean = float(g.mean())
    light = 1.0 - min(abs(mean - 125.0) / 125.0, 1.0)
    face = 0.0
    if faces:
        fw = max(f[2] for f in faces) / g.shape[1]
        face = 1.0 if 0.18 <= fw <= 0.7 else 0.4
    return round(35 * sharp + 25 * contrast + 20 * light + 20 * face, 2)


def pick_times(scored: list[tuple[float, float, np.ndarray]], k: int = 3) -> list[float]:
    """The `k` best (time, score) points that are far enough apart and not look-alikes. `scored` = (time_fraction, score, tiny image)."""
    chosen: list[tuple[float, float, np.ndarray]] = []
    for frac, score, tiny in sorted(scored, key=lambda s: -s[1]):
        if score <= 0:
            continue
        if any(abs(frac - c[0]) < MIN_GAP_FRACTION for c in chosen):
            continue
        if any(float(np.mean(np.abs(tiny - c[2]))) < 6.0 for c in chosen):      # nearly the same picture
            continue
        chosen.append((frac, score, tiny))
        if len(chosen) >= k:
            break
    return sorted(c[0] for c in chosen)


def sample_gray_frames(video_path: str, duration: float, ffmpeg: str = "ffmpeg", n: int = SAMPLES) -> list[tuple[float, np.ndarray]]:
    """(time as a fraction of the video, small greyscale frame) for `n` evenly spread points, from one FFmpeg run."""
    if duration <= 0:
        return []
    fps = n / duration
    r = subprocess.run(
        [ffmpeg, "-v", "error", "-i", video_path, "-vf", f"fps={fps:.5f},scale={SMALL_W}:{SMALL_H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, timeout=120,
    )
    size = SMALL_W * SMALL_H
    data = np.frombuffer(r.stdout, dtype=np.uint8)
    count = len(data) // size
    frames = []
    for i in range(count):
        frac = (i + 0.5) / max(count, 1)
        if EDGE_MARGIN <= frac <= 1 - EDGE_MARGIN:
            frames.append((frac, data[i * size:(i + 1) * size].reshape(SMALL_H, SMALL_W)))
    return frames


def best_fractions(video_path: str, duration: float, ffmpeg: str = "ffmpeg", k: int = 3) -> list[float]:
    """Time points (0-1) of the best `k` frames, or [] when nothing could be measured (the caller then uses fixed points)."""
    from app.services import thumbnail_checks
    try:
        frames = sample_gray_frames(video_path, duration, ffmpeg)
        scored = []
        for frac, gray in frames:
            try:
                faces = thumbnail_checks._faces(gray)
            except Exception:  # noqa: BLE001
                faces = []
            scored.append((frac, frame_score(gray, faces), gray.astype(np.float32)))
        return pick_times(scored, k)
    except Exception:  # noqa: BLE001
        return []
