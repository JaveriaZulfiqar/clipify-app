"""Repurpose: the clips were saved but the page forgot them on going back, and each clip was encoded twice."""
import shutil
import subprocess

import pytest

from app.services.highlight_detection import clip_command, group_clips


def test_each_clip_is_one_encode_that_starts_at_zero():
    cmd = clip_command("ffmpeg", "src.mp4", 61.5, 101.25, "crop=1,ass=c.ass", "out.mp4")
    assert cmd.count("-i") == 1 and cmd.count("libx264") == 1
    assert cmd.index("-ss") < cmd.index("-i")            # input seek: the clip's own time starts at 0, as the captions expect
    assert cmd[cmd.index("-t") + 1] == "39.75"
    assert cmd[cmd.index("-vf") + 1] == "crop=1,ass=c.ass"


def test_clips_are_grouped_by_the_upload_they_came_from():
    rows = [
        {"project_id": "a2", "title": "A two", "batch": "A", "file_name": "talk.mp4", "source_start": 90, "created_at": "2026-12-05T10:02:00"},
        {"project_id": "a1", "title": "A one", "batch": "A", "file_name": "talk.mp4", "source_start": 10, "created_at": "2026-12-05T10:01:00"},
        {"project_id": "b1", "title": "B one", "batch": "B", "file_name": "vlog.mp4", "source_start": 5, "created_at": "2026-12-06T09:00:00"},
        {"project_id": "old", "title": "Old", "batch": None, "source_start": 0, "created_at": "2026-12-07T00:00:00"},
    ]
    groups = group_clips(rows)
    assert [g["batch"] for g in groups] == ["B", "A", "earlier"]          # newest upload first, unlabelled old clips last
    assert [c["project_id"] for c in groups[1]["clips"]] == ["a1", "a2"]  # in the order they appear in the video
    assert groups[1]["file_name"] == "talk.mp4" and groups[1]["created_at"] == "2026-12-05T10:02:00"
    assert group_clips([]) == []


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs ffmpeg")
def test_the_one_pass_cut_has_the_right_length(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=24:duration=12", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=12", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(src)],
                   check=True, capture_output=True)
    out = tmp_path / "out.mp4"
    subprocess.run(clip_command("ffmpeg", str(src), 3.0, 8.0, "scale=180:320", str(out), "ultrafast"), check=True, capture_output=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               check=True, capture_output=True, text=True).stdout)
    assert abs(dur - 5.0) < 0.15
