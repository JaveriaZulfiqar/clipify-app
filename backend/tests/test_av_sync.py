"""Picture, voice and captions stay together: scene cuts land on the frame of the word they belong to, and the joined video is
exactly as long as the voice, however many scenes there are. Before this, every scene came out up to one frame long ("-t" rounds
up), and 30 scenes put the picture about half a second behind the narration."""
import subprocess
import sys
import types
from pathlib import Path

import pytest

try:
    import moviepy  # noqa: F401
except ImportError:  # the worker image has MoviePy; on a laptop the FFmpeg-only code under test does not need it
    fake = types.ModuleType("moviepy")
    fake.ColorClip = fake.VideoFileClip = object
    sys.modules["moviepy"] = fake
    sys.modules["moviepy.video"] = types.ModuleType("moviepy.video")
    fx = types.ModuleType("moviepy.video.fx")
    fx.Loop = object
    sys.modules["moviepy.video.fx"] = fx
try:
    import faster_whisper  # noqa: F401
except ImportError:
    fw = types.ModuleType("faster_whisper")
    fw.WhisperModel = object
    sys.modules["faster_whisper"] = fw

from app.services import scene_render, video_assembly  # noqa: E402
from app.services.transcription import WordTiming  # noqa: E402
from app.services.video_editing import Scene, plan_scenes  # noqa: E402

ffmpeg_missing = subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0


def _frames(path: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return int(out.strip())


def _scenes(starts: list[float], end: float) -> list[Scene]:
    bounds = starts + [end]
    return [Scene(start=bounds[i], end=bounds[i + 1], words=[WordTiming("w", bounds[i], bounds[i + 1])]) for i in range(len(starts))]


def test_cuts_are_measured_from_the_voice_not_added_up():
    # 30 awkward scene lengths: rounding each one would drift, cutting on the nearest frame of the real time does not.
    starts = [0.37 + i * 2.53 for i in range(30)]
    scenes = _scenes(starts, starts[-1] + 2.51)
    cuts = video_assembly.frame_cuts(scenes)
    assert cuts[0] == 0                                        # the first picture starts with the video, not at the first word
    for sc, c in zip(scenes[1:], cuts[1:-1]):
        assert abs(c / 24 - sc.start) <= 0.5 / 24 + 1e-9       # every cut within half a frame of its word
    assert abs(cuts[-1] / 24 - scenes[-1].end) <= 0.5 / 24 + 1e-9


def test_a_left_over_last_word_joins_the_scene_before():
    words = [WordTiming(f"w{i}", i * 0.5, i * 0.5 + 0.45) for i in range(11)]   # 5.45 s of speech, listicle pace 2.5 s
    scenes = plan_scenes(words, "listicle")
    assert scenes[-1].end - scenes[-1].start >= 1.0
    assert sum(len(s.words) for s in scenes) == 11


@pytest.mark.skipif(ffmpeg_missing, reason="needs ffmpeg")
@pytest.mark.parametrize("duration", [2.51, 2.53, 1.99, 3.04])
def test_each_scene_file_has_exactly_the_planned_frames(tmp_path, duration):
    dst = tmp_path / "s.mp4"
    scene_render.render_color_scene((10, 10, 10), duration, dst)
    assert _frames(dst) == round(duration * 24)


@pytest.mark.skipif(ffmpeg_missing, reason="needs ffmpeg")
def test_the_joined_video_is_as_long_as_the_voice(tmp_path, monkeypatch):
    monkeypatch.setattr(video_assembly, "_prefetch_candidates", lambda *a, **k: [])      # colour scenes: no network
    monkeypatch.setattr(video_assembly.scene_render, "FRAME_SIZE", (108, 192))
    monkeypatch.setattr(video_assembly, "FRAME_SIZE", (108, 192))
    starts = [0.3 + i * 1.37 for i in range(12)]
    scenes = _scenes(starts, starts[-1] + 1.41)
    voice = tmp_path / "voice.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=300:duration={scenes[-1].end}", str(voice)],
                   check=True)
    out = tmp_path / "out.mp4"
    video_assembly.assemble_scenes(scenes, str(voice), str(out), work_dir=str(tmp_path / "wd"))
    joined = tmp_path / "wd" / "joined.mp4"
    assert _frames(joined) == video_assembly.frame_cuts(scenes)[-1]
    assert abs(_frames(joined) / 24 - scenes[-1].end) <= 1 / 24


@pytest.mark.skipif(ffmpeg_missing, reason="needs ffmpeg")
def test_the_presenter_is_laid_over_the_whole_video_in_one_pass(tmp_path):
    joined = tmp_path / "joined.mp4"
    card = tmp_path / "card.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=1080x1920:r=24:d=3", "-c:v", "libx264",
                    "-preset", "ultrafast", str(joined)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x320:r=15:d=3", "-c:v", "libx264",
                    "-preset", "ultrafast", str(card)], check=True)
    out = video_assembly.overlay_presenter(joined, card, tmp_path, "top")
    assert out is not None and out.exists()
    assert abs(_frames(out) - 72) <= 1                         # same length as the scenes underneath
    # The card's red is in the top-right corner, the blue scene everywhere else.
    x = 1080 - video_assembly.PRESENTER_CARD - video_assembly.PRESENTER_MARGIN + 100
    px = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(out), "-frames:v", "1", "-vf", f"format=rgb24,crop=1:1:{x}:300",
                         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    assert px[0] > 150 and px[2] < 100


def test_real_photos_are_a_seasoning_not_the_whole_video():
    # A 12-scene video about one actor used to come out as 8 zooming stills and only 4 moving clips.
    slots = video_assembly.photo_slots(["Fawad Khan"] * 12)
    assert 1 <= len(slots) <= 3
    assert 0 not in slots                                            # the hook is always moving footage
    assert all(b - a > 1 for a, b in zip(slots, slots[1:]))          # never two stills in a row
    assert video_assembly.photo_slots([None] * 6) == []
    assert len(video_assembly.photo_slots(["A"] * 4)) == 1


def test_a_photo_scene_is_standard_video_range(tmp_path):
    photo = tmp_path / "p.jpg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=1", "-frames:v", "1", str(photo)], check=True)
    out = tmp_path / "s.mp4"
    scene_render.render_image_scene(photo, 1.0, out, "ffmpeg")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True).stdout.strip()
    assert probe == "yuv420p"   # not yuvj420p, which the final check flags and some players show washed out
