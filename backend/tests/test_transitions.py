import shutil
import subprocess

import pytest

from app.services import consistency, transitions

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def clip(path, color, seconds):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={color}:s=180x320:r=24:d={seconds}", "-pix_fmt", "yuv420p", "-c:v", "libx264", str(path)], check=True)


def pixel(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-vf", "scale=4:4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return tuple(raw[:3])


def test_crossfade_keeps_the_total_length_of_hard_cuts_and_blends_at_the_cut(tmp_path):
    slots, fade = [1.0, 1.5, 1.0], 0.4
    files = []
    for i, (color, d) in enumerate(zip(("red", "lime", "blue"), slots)):
        p = tmp_path / f"s{i}.mp4"
        clip(p, color, d + (fade if i < 2 else 0))               # every scene but the last carries the extra tail
        files.append(p)
    out = tmp_path / "joined.mp4"
    transitions.crossfade_join(files, slots, fade, str(out))
    dur = consistency.probe_duration(str(out))
    assert abs(dur - sum(slots)) < 0.12, dur                   # same length as hard cuts: audio sync is untouched
    r, g, b = pixel(out, 0.5)
    assert r > 180 and g < 60 and b < 60                       # middle of scene 1: pure red
    r, g, b = pixel(out, 1.2)                                  # inside the first fade (1.0 to 1.4 s): a blend, neither pure red nor pure green
    assert 40 < r < 220 and 40 < g < 220
    r, g, b = pixel(out, 2.0)
    assert g > 180 and r < 70 and b < 70                       # scene 2 again, clean


def test_single_scene_is_just_copied(tmp_path):
    p = tmp_path / "a.mp4"
    clip(p, "red", 1.0)
    out = tmp_path / "o.mp4"
    transitions.crossfade_join([p], [1.0], 0.2, str(out))
    assert abs(consistency.probe_duration(str(out)) - 1.0) < 0.1


def test_nothing_to_join_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        transitions.crossfade_join([], [], 0.2, str(tmp_path / "x.mp4"))
