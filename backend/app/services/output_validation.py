"""Deterministic integrity check of a finished video file.

A render can "succeed" and still hand the user a file with no sound, the wrong
size, or an ending that is shorter than the voiceover. This reads the file's
real properties with ffprobe and compares them with what the pipeline is
supposed to produce (1080x1920, 24 fps, H.264 + AAC, as long as the voice).

`validate_video` returns {"passed", "critical", "problems", "checks"}:
  critical  — the file is unusable (no video stream, no audio stream, no length):
              the caller should fail the render rather than ship it;
  problems  — everything that differs from expectations (wrong size, fps,
              pixel format, length gap, audio/video drift), recorded and shown
              to the user but not fatal.
"""
import json
import subprocess

EXPECTED = {"width": 1080, "height": 1920, "fps": 24.0, "video_codec": "h264", "audio_codec": "aac", "pix_fmt": "yuv420p"}
FPS_TOLERANCE = 0.6
LENGTH_TOLERANCE_S = 1.0   # video vs voiceover
DRIFT_TOLERANCE_S = 0.5    # video stream vs audio stream inside the file: recorded and shown
DRIFT_FATAL_S = 2.0        # beyond this the picture ends well before (or after) the voice: the file is not worth publishing
MIN_BYTES = 10_000


def _fps(rate: str | None) -> float | None:
    try:
        num, _, den = (rate or "").partition("/")
        return float(num) / float(den or 1) if float(den or 1) else None
    except ValueError:
        return None


def _num(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def evaluate_probe(info: dict, size_bytes: int, expected: dict | None = None, voice_seconds: float | None = None) -> dict:
    """Pure function over ffprobe's JSON (`-show_streams -show_format`), so it can be tested without any file."""
    exp = {**EXPECTED, **(expected or {})}
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = _num((info.get("format") or {}).get("duration"))
    critical: list[str] = []
    problems: list[str] = []
    checks: dict = {"duration_s": duration, "size_bytes": size_bytes}

    if video is None:
        critical.append("the file has no video stream")
    if audio is None:
        critical.append("the file has no audio stream")
    if not duration or duration <= 0.5:
        critical.append("the file has no usable length")
    if size_bytes < MIN_BYTES:
        critical.append(f"the file is only {size_bytes} bytes")

    if video is not None:
        w, h = video.get("width"), video.get("height")
        fps = _fps(video.get("avg_frame_rate")) or _fps(video.get("r_frame_rate"))
        checks.update({"width": w, "height": h, "fps": round(fps, 2) if fps else None,
                       "video_codec": video.get("codec_name"), "pix_fmt": video.get("pix_fmt")})
        if (w, h) != (exp["width"], exp["height"]):
            problems.append(f"size is {w}x{h}, expected {exp['width']}x{exp['height']}")
        if fps is None or abs(fps - exp["fps"]) > FPS_TOLERANCE:
            problems.append(f"frame rate is {round(fps, 2) if fps else 'unknown'}, expected {exp['fps']:g}")
        if video.get("codec_name") != exp["video_codec"]:
            problems.append(f"video codec is {video.get('codec_name')}, expected {exp['video_codec']}")
        if video.get("pix_fmt") != exp["pix_fmt"]:
            problems.append(f"pixel format is {video.get('pix_fmt')}, players expect {exp['pix_fmt']}")

    if audio is not None:
        checks.update({"audio_codec": audio.get("codec_name"), "sample_rate": audio.get("sample_rate")})
        if audio.get("codec_name") != exp["audio_codec"]:
            problems.append(f"audio codec is {audio.get('codec_name')}, expected {exp['audio_codec']}")

    if video is not None and audio is not None:
        v_len, a_len = _num(video.get("duration")), _num(audio.get("duration"))
        if v_len is not None and a_len is not None:
            drift = abs(v_len - a_len)
            checks["av_drift_s"] = round(drift, 3)
            if drift > DRIFT_FATAL_S:
                critical.append(f"the picture and the sound differ by {drift:.1f}s: the video ends {'before' if v_len < a_len else 'after'} the voice")
            elif drift > DRIFT_TOLERANCE_S:
                problems.append(f"picture and sound differ by {drift:.1f}s inside the file")

    if voice_seconds and duration:
        gap = abs(duration - voice_seconds)
        checks["length_gap_s"] = round(gap, 3)
        if gap > LENGTH_TOLERANCE_S:
            problems.append(f"video is {duration:.1f}s but the voiceover is {voice_seconds:.1f}s")

    return {"passed": not critical and not problems, "critical": critical, "problems": problems, "checks": checks}


def validate_video(path: str, expected: dict | None = None, voice_seconds: float | None = None) -> dict:
    """ffprobe the file and evaluate it. ffprobe failing is itself a critical problem."""
    import os

    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
        info = json.loads(out)
        size = os.path.getsize(path)
    except Exception as e:  # noqa: BLE001
        return {"passed": False, "critical": [f"the file could not be read: {str(e)[:120]}"], "problems": [], "checks": {}}
    return evaluate_probe(info, size, expected, voice_seconds)
