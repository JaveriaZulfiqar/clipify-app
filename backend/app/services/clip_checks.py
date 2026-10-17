"""Automatic quality and consistency checks around generated video.

Two jobs, both cheap (a few tiny ffmpeg decodes, no ML):

1. Gate for AI-generated clips — reject a clip that is black/blank, frozen
   (no motion), or smeared, so the caller tries the next model or falls back
   to stock footage instead of putting a dead clip in the video.
2. Guarantees for scene regeneration — colour-match the new segment to the
   frames on either side of it, then verify the result: the audio is
   byte-identical, the length is unchanged, and the parts outside the edited
   range still match the original.
"""
import subprocess

import numpy as np

SAMPLE = 96  # frames are analysed at SAMPLE px wide — plenty for these checks


def _frames(path: str, fps: float = 3, start: float | None = None, duration: float | None = None) -> np.ndarray:
    """RGB frames as (n, h, w, 3) uint8, scaled to SAMPLE px wide."""
    cmd = ["ffmpeg", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", path]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vf", f"fps={fps},scale={SAMPLE}:{SAMPLE * 16 // 9}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    h = SAMPLE * 16 // 9
    n = len(raw) // (SAMPLE * h * 3)
    return np.frombuffer(raw[: n * SAMPLE * h * 3], dtype=np.uint8).reshape(n, h, SAMPLE, 3)


def check_generated_clip(path: str) -> tuple[bool, str]:
    """(ok, reason). Thresholds are deliberately forgiving — they exist to
    catch broken output (black, frozen, noise), not to judge taste."""
    try:
        frames = _frames(path)
    except Exception as e:  # unreadable file
        return False, f"unreadable: {e}"
    if len(frames) < 3:
        return False, "too few frames"
    gray = frames.astype(np.float32).mean(axis=3)
    if gray.mean() < 14 or gray.std() < 6:
        return False, "black or blank"
    motion = float(np.abs(np.diff(gray, axis=0)).mean())
    if motion < 0.4:
        return False, "frozen (no motion)"
    if motion > 60:
        return False, "noise (extreme frame-to-frame change)"
    return True, "ok"


def _mean_rgb(frames: np.ndarray) -> np.ndarray:
    return frames.reshape(-1, 3).astype(np.float32).mean(axis=0)


def seam_color_filter(original_path: str, segment_path: str, start: float, end: float, total: float) -> str | None:
    """ffmpeg filter that nudges the new segment's colour toward the footage
    right before and after it, so the cut feels less like a different video.
    Half-strength and clamped to +/-15% per channel; None when the segment
    already matches closely."""
    neighbours = []
    if start > 0.3:
        neighbours.append(_mean_rgb(_frames(original_path, fps=4, start=max(start - 0.5, 0), duration=0.5)))
    if end < total - 0.3:
        neighbours.append(_mean_rgb(_frames(original_path, fps=4, start=end, duration=0.5)))
    if not neighbours:
        return None
    target = np.mean(neighbours, axis=0)
    current = _mean_rgb(_frames(segment_path, fps=3))
    gains = np.clip(1 + 0.5 * (target / np.maximum(current, 1) - 1), 0.85, 1.15)
    if np.all(np.abs(gains - 1) < 0.03):
        return None
    r, g, b = (f"{x:.3f}" for x in gains)
    return f"colorchannelmixer=rr={r}:gg={g}:bb={b}"


def _audio_md5(path: str) -> str:
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-c", "copy", "-f", "md5", "-"],
        capture_output=True, text=True,
    ).stdout
    return out.strip()


def _duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True,
    ).stdout
    return float(out.strip() or 0)


def _region_diff(a: str, b: str, start: float, length: float) -> float:
    fa, fb = _frames(a, fps=2, start=start, duration=length), _frames(b, fps=2, start=start, duration=length)
    n = min(len(fa), len(fb))
    if n == 0:
        return 0.0
    return float(np.abs(fa[:n].astype(np.float32) - fb[:n].astype(np.float32)).mean())


def verify_regeneration(original: str, edited: str, start: float, end: float) -> dict:
    """Proof that only [start, end) changed. `passed` requires identical
    audio, the same length (+/-0.25s), and the untouched regions within a
    small tolerance (re-encoding makes exact pixel equality unrealistic;
    measured drift on real footage was ~0.2)."""
    total = _duration(original)
    before = _region_diff(original, edited, 0, max(start - 0.4, 0)) if start > 0.8 else None
    after = _region_diff(original, edited, end + 0.4, total - end - 0.4) if total - end > 0.8 else None
    audio_same = _audio_md5(original) == _audio_md5(edited)
    delta = abs(_duration(edited) - total)
    diffs = [d for d in (before, after) if d is not None]
    passed = audio_same and delta <= 0.25 and all(d <= 6.0 for d in diffs)
    return {
        "passed": passed, "audio_identical": audio_same, "duration_delta": round(delta, 3),
        "outside_diff_before": None if before is None else round(before, 2),
        "outside_diff_after": None if after is None else round(after, 2),
    }


def find_bad_sections(path: str, scenes: list[dict] | None = None, fps: int = 4, min_len: float = 0.9) -> list[dict]:
    """Scans a finished (pre-caption) video for stretches worth replacing:
    black frames, blank/solid-colour stretches (typically a scene that found
    no footage), frozen picture, and soft/blurry footage. Returns
    [{start, end, reason, scene_index}]; when `scenes` is given, a flagged
    stretch is widened to the whole scene it mostly covers, so the fix
    replaces a clean shot rather than a fragment."""
    frames = _frames(path, fps=fps)
    n = len(frames)
    if n < 4:
        return []
    gray = frames.astype(np.float32).mean(axis=3)
    luma = gray.mean(axis=(1, 2))
    spread = gray.std(axis=(1, 2))
    sharp = np.abs(np.diff(gray, axis=2)).mean(axis=(1, 2)) + np.abs(np.diff(gray, axis=1)).mean(axis=(1, 2))
    motion = np.r_[1.0, np.abs(np.diff(gray, axis=0)).mean(axis=(1, 2))]
    live = (luma[: len(sharp)] >= 18) & (spread[: len(sharp)] >= 7)
    med_sharp = float(np.median(sharp[live])) if live.any() else float(np.median(sharp))

    reasons: list[str | None] = [None] * n
    for i in range(n):
        if luma[i] < 18:
            reasons[i] = "Black frames"
        elif spread[i] < 7:
            reasons[i] = "Blank or solid colour (no footage)"
        elif med_sharp > 2 and sharp[min(i, len(sharp) - 1)] < 0.55 * med_sharp:
            reasons[i] = "Soft or blurry footage"
    still = 0  # frozen picture: near-zero change for 1.5s+
    for i in range(n):
        still = still + 1 if motion[i] < 0.3 else 0
        if still >= int(1.5 * fps):
            for j in range(i - still + 1, i + 1):
                reasons[j] = reasons[j] or "Frozen picture"

    runs: list[dict] = []
    i = 0
    while i < n:
        if reasons[i] is None:
            i += 1
            continue
        j = i
        while j + 1 < n and reasons[j + 1] is not None:
            j += 1
        labels = [r for r in reasons[i : j + 1] if r]
        reason = max(set(labels), key=labels.count)
        # Softness is a weaker signal than black/blank/frozen, so it needs a
        # longer stretch before it is worth flagging.
        needed = max(min_len, 1.5) if reason.startswith("Soft") else min_len
        if (j - i + 1) / fps >= needed:
            runs.append({"start": i / fps, "end": (j + 1) / fps, "reason": reason})
        i = j + 1

    out: list[dict] = []
    for run in runs:
        best, best_overlap = None, 0.0
        for s in scenes or []:
            overlap = min(run["end"], s["end"]) - max(run["start"], s["start"])
            if overlap > best_overlap:
                best, best_overlap = s, overlap
        if best is not None and best_overlap >= 0.5 * (run["end"] - run["start"]):
            run = {**run, "start": float(best["start"]), "end": float(best["end"]), "scene_index": best.get("index")}
        else:
            run = {**run, "scene_index": None}
        if not any(o["start"] == run["start"] and o["end"] == run["end"] for o in out):
            out.append(run)
    return out


def _color_hist(frames: np.ndarray) -> np.ndarray:
    q = (frames // 64).reshape(-1, 3).astype(np.int64)
    h = np.bincount(q[:, 0] * 16 + q[:, 1] * 4 + q[:, 2], minlength=64).astype(np.float64)
    return h / max(h.sum(), 1.0)


def novelty(original: str, start: float, end: float, candidate: str) -> float:
    """0 = the candidate looks like what is being replaced, 1 = completely
    different. Compares the overall colour make-up and the average layout of
    the old range against the candidate, so the same clip at a different
    start point (or a near-duplicate shot) scores low."""
    old = _frames(original, fps=3, start=start, duration=max(end - start, 0.5))
    new = _frames(candidate, fps=3)
    if len(old) == 0 or len(new) == 0:
        return 1.0
    hist = 0.5 * float(np.abs(_color_hist(old) - _color_hist(new)).sum())
    layout = float(np.abs(old.astype(np.float32).mean(axis=0) - new.astype(np.float32).mean(axis=0)).mean()) / 255.0
    return round(max(hist, layout * 2.0), 3)
