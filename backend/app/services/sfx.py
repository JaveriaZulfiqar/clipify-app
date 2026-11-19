"""Sound effects on scene cuts.

The effect files are synthesised by scripts/generate_sfx.py (no recordings). When a video is assembled with an effect chosen, one
copy of it is placed at the start of every scene after the first, a quiet track as long as the voice is written, and that track is
mixed under the voice. Nothing is applied unless the person chooses an effect, and a failure here never fails the render: the video
keeps its plain audio.
"""
import logging
import subprocess
import wave
from pathlib import Path

import numpy as np

log = logging.getLogger("uvicorn.error")

SFX_DIR = Path(__file__).resolve().parent.parent / "sfx"
SR = 44100

SFX_STYLES = [
    {"key": "whoosh", "label": "Whoosh", "hint": "A soft pass of air on every cut. Works for almost anything."},
    {"key": "swipe", "label": "Swipe", "hint": "A quick, bright sweep. Good for lists and tips."},
    {"key": "pop", "label": "Pop", "hint": "A small, friendly pop. Good for fun facts."},
    {"key": "click", "label": "Click", "hint": "A tiny tick. Good for fast, informative videos."},
    {"key": "ding", "label": "Ding", "hint": "A short bell. Good for facts and good news."},
    {"key": "hit", "label": "Impact", "hint": "A low thud. Good for dramatic stories."},
    {"key": "sparkle", "label": "Sparkle", "hint": "A rising shimmer. Good for motivation."},
    {"key": "riser", "label": "Riser", "hint": "A tension build. Best used with only a few scenes."},
]
SFX_KEYS = {s["key"] for s in SFX_STYLES}

# Effects must sit under the voice. 100 % on the slider is this much of the effect file's own level.
MAX_GAIN = 0.55
MIN_GAP_SECONDS = 0.8   # two cuts closer than this share one effect, so quick cuts do not turn into a rattle


def available() -> list[dict]:
    return [s for s in SFX_STYLES if (SFX_DIR / f"{s['key']}.wav").exists()]


def load_effect(key: str) -> np.ndarray:
    if key not in SFX_KEYS:
        raise ValueError(f"Unknown sound effect: {key}")
    path = SFX_DIR / f"{key}.wav"
    with wave.open(str(path), "rb") as w:
        if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError(f"{path.name} is not 44.1 kHz mono 16-bit")
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def cut_times(scene_starts: list[float]) -> list[float]:
    """Where effects go: the start of every scene after the first, dropping any that is too close to the one before."""
    out: list[float] = []
    for t in sorted(scene_starts)[1:]:
        if not out or t - out[-1] >= MIN_GAP_SECONDS:
            out.append(float(t))
    return out


def build_track(times: list[float], total_seconds: float, key: str, volume: int) -> np.ndarray:
    """Silence of `total_seconds` with the effect placed at each time. `volume` is 0-100."""
    gain = max(0, min(100, int(volume))) / 100 * MAX_GAIN
    n = int(total_seconds * SR)
    track = np.zeros(n, dtype=np.float32)
    effect = load_effect(key) * gain
    for t in times:
        # the effect leads the cut a little, so the sound arrives with the new picture rather than after it
        start = max(0, int((t - 0.12) * SR))
        if start >= n:
            continue
        end = min(start + len(effect), n)
        track[start:end] += effect[: end - start]
    return np.clip(track, -1.0, 1.0)


def write_wav(path: Path, track: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((track * 32767).astype("<i2").tobytes())


def mix_into_voice(voice_path: str, scene_starts: list[float], total_seconds: float, key: str, volume: int,
                   out_path: str, work_dir: Path, ffmpeg: str = "ffmpeg") -> bool:
    """Writes voice + effects to out_path. True when it worked; False (and out_path untouched) on any problem, so callers keep the
    plain voice."""
    try:
        times = cut_times(scene_starts)
        if not times or volume <= 0:
            return False
        track_path = Path(work_dir) / "sfx_track.wav"
        write_wav(track_path, build_track(times, total_seconds, key, volume))
        # Two inputs, both running the whole length: amix halves the sum, so the volume(2) puts it back. The limiter keeps the
        # sum from clipping where an effect lands on a loud syllable.
        subprocess.run(
            [ffmpeg, "-y", "-i", voice_path, "-i", str(track_path),
             "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0,volume=2,alimiter=limit=0.95[out]",
             "-map", "[out]", "-c:a", "libmp3lame", "-q:a", "2", out_path],
            check=True, capture_output=True,
        )
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("sound effects skipped: %s", e)
        return False
