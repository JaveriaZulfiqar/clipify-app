"""Integrity check of finished videos (app/services/output_validation.py)."""
import importlib.util
import pathlib
import shutil
import subprocess

import pytest

_spec = importlib.util.spec_from_file_location(
    "output_validation", pathlib.Path(__file__).resolve().parent.parent / "app" / "services" / "output_validation.py")
ov = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ov)

GOOD = {
    "streams": [
        {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "avg_frame_rate": "24/1", "pix_fmt": "yuv420p", "duration": "30.00"},
        {"codec_type": "audio", "codec_name": "aac", "sample_rate": "44100", "duration": "30.02"},
    ],
    "format": {"duration": "30.02"},
}


def _with(**changes):
    import copy
    info = copy.deepcopy(GOOD)
    for key, value in changes.items():
        kind, field = key.split("__")
        stream = next(s for s in info["streams"] if s["codec_type"] == kind)
        stream[field] = value
    return info


def test_good_file_passes():
    r = ov.evaluate_probe(GOOD, 5_000_000, voice_seconds=30.0)
    assert r["passed"] and not r["critical"] and not r["problems"]
    assert r["checks"]["length_gap_s"] == 0.02


def test_missing_audio_is_critical():
    info = {"streams": [GOOD["streams"][0]], "format": GOOD["format"]}
    r = ov.evaluate_probe(info, 5_000_000)
    assert r["critical"] == ["the file has no audio stream"] and not r["passed"]


def test_missing_video_and_tiny_file_are_critical():
    r = ov.evaluate_probe({"streams": [GOOD["streams"][1]], "format": {"duration": "0.1"}}, 100)
    # audio is present, so exactly three of the four critical checks fire
    assert r["critical"] == ["the file has no video stream", "the file has no usable length", "the file is only 100 bytes"]


def test_wrong_size_fps_and_pixel_format_are_reported_not_fatal():
    r = ov.evaluate_probe(_with(video__width=720, video__height=1280, video__avg_frame_rate="30/1", video__pix_fmt="yuv444p"), 5_000_000)
    assert not r["critical"] and not r["passed"]
    text = " ".join(r["problems"])
    assert "720x1280" in text and "frame rate" in text and "pixel format" in text


def test_ntsc_frame_rate_is_accepted():
    assert ov.evaluate_probe(_with(video__avg_frame_rate="24000/1001"), 5_000_000)["passed"]


def test_video_shorter_than_voice_is_reported():
    r = ov.evaluate_probe(GOOD, 5_000_000, voice_seconds=33.0)
    assert any("voiceover is 33.0s" in p for p in r["problems"])


def test_audio_video_drift_is_reported():
    r = ov.evaluate_probe(_with(audio__duration="31.5"), 5_000_000)
    assert any("differ by" in p for p in r["problems"]) and not r["critical"]   # 1.5 s: shown, not fatal


def test_picture_ending_long_before_the_voice_is_fatal():
    # the bug this guards against: the picture track came out 54.7 s long next to 64.8 s of narration
    r = ov.evaluate_probe(_with(audio__duration="41.0"), 5_000_000)
    assert r["critical"] and "before the voice" in r["critical"][0] and not r["passed"]


def test_unreadable_file(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video" * 2000)
    r = ov.validate_video(str(bad))
    assert not r["passed"] and r["critical"]


needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not installed")


def _make(path, size="1080x1920", audio=True, fps=24, seconds=2):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r={fps}:d={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:d={seconds}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"] + (["-c:a", "aac"] if audio else ["-an"]) + [str(path)]
    subprocess.run(cmd, check=True)


@needs_ffmpeg
def test_real_good_file(tmp_path):
    _make(tmp_path / "ok.mp4")
    r = ov.validate_video(str(tmp_path / "ok.mp4"), voice_seconds=2.0)
    assert r["passed"], r


@needs_ffmpeg
def test_real_file_without_audio_is_critical(tmp_path):
    _make(tmp_path / "mute.mp4", audio=False)
    assert "the file has no audio stream" in ov.validate_video(str(tmp_path / "mute.mp4"))["critical"]


@needs_ffmpeg
def test_real_wrong_size_is_a_problem(tmp_path):
    _make(tmp_path / "small.mp4", size="640x360")
    r = ov.validate_video(str(tmp_path / "small.mp4"))
    assert not r["critical"] and any("640x360" in p for p in r["problems"])
