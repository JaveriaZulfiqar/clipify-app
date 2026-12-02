"""FFmpeg-only scene building and the single combined encode: sizes, lengths, looping, black-clip detection, identical-settings
concat, and that both outputs of the combined pass come from one run."""
import pathlib
import shutil
import subprocess
import sys

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import encode, scene_render as sr  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def make_clip(path, seconds, size="640x360", black=False):
    source = f"color=c=black:s={size}:r=30:d={seconds}" if black else f"testsrc2=s={size}:r=30:d={seconds}"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", source,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True, capture_output=True)


def probe(path, entries):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", f"stream={entries}",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout.strip()
    return out.split(",")


def duration(path):
    return sr.probe_duration(path)


def test_landscape_stock_clip_becomes_a_vertical_scene_of_the_asked_length(tmp_path):
    src, dst = tmp_path / "s.mp4", tmp_path / "scene.mp4"
    make_clip(src, 6)
    sr.render_stock_scene(src, 1.0, 3.0, dst)
    w, h, _fps = probe(dst, "width,height,r_frame_rate")
    assert (int(w), int(h)) == (1080, 1920)
    assert duration(dst) == pytest.approx(3.0, abs=0.15)


def test_a_clip_shorter_than_the_scene_is_looped_to_fill_it(tmp_path):
    src, dst = tmp_path / "s.mp4", tmp_path / "scene.mp4"
    make_clip(src, 2)
    sr.render_stock_scene(src, 0.0, 5.0, dst)
    assert duration(dst) == pytest.approx(5.0, abs=0.2)


def test_colour_scene_has_the_same_size_and_length(tmp_path):
    dst = tmp_path / "c.mp4"
    sr.render_color_scene((245, 158, 11), 2.5, dst)
    w, h, _ = probe(dst, "width,height,r_frame_rate")
    assert (int(w), int(h)) == (1080, 1920) and duration(dst) == pytest.approx(2.5, abs=0.15)


def test_stock_and_colour_scenes_join_by_stream_copy(tmp_path):
    a, b, src = tmp_path / "a.mp4", tmp_path / "b.mp4", tmp_path / "s.mp4"
    make_clip(src, 4)
    sr.render_stock_scene(src, 0.0, 2.0, a)
    sr.render_color_scene((10, 10, 10), 1.5, b)
    lst = tmp_path / "l.txt"
    lst.write_text(f"file '{a}'\nfile '{b}'\n")
    out = tmp_path / "j.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
                   check=True, capture_output=True)
    assert duration(out) == pytest.approx(3.5, abs=0.25)


def test_black_footage_is_rejected_and_normal_footage_is_not(tmp_path):
    black, good = tmp_path / "black.mp4", tmp_path / "good.mp4"
    make_clip(black, 4, black=True)
    make_clip(good, 4)
    assert sr.frame_problem(black, 0.0, 3.0) == "black"
    assert sr.frame_problem(good, 0.0, 3.0) is None


def test_a_missing_file_is_not_called_a_problem(tmp_path):
    assert sr.frame_problem(tmp_path / "nope.mp4", 0.0, 3.0) is None


def test_combined_pass_writes_both_files_with_audio_and_equal_length(tmp_path):
    raw, graded, final = tmp_path / "raw.mp4", tmp_path / "graded.mp4", tmp_path / "final.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=24:d=3",
                    "-f", "lavfi", "-i", "sine=frequency=330:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(raw)], check=True, capture_output=True)
    # drawbox stands in for the caption filter (the local ffmpeg may lack libass; the server's has it)
    encode.grade_and_caption(str(raw), "crop=ih*9/16:ih,scale=1080:1920,eq=brightness=0", "drawbox=x=0:y=1500:w=1080:h=200:color=red@1:t=fill",
                             str(graded), str(final))
    for f in (graded, final):
        assert duration(f) == pytest.approx(3.0, abs=0.2)
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(f)],
                                 capture_output=True, text=True).stdout.split()
        assert "video" in streams and "audio" in streams
    # The caption stand-in is only in final.mp4, graded.mp4 stays clean
    def red_at_bottom(path):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1", "-vf", "crop=100:100:500:1550,scale=1:1",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        return r.stdout[0] > 180 and r.stdout[1] < 80
    assert red_at_bottom(final) and not red_at_bottom(graded)


def test_command_has_exactly_one_input_and_two_outputs():
    cmd = encode.grade_and_caption_command("raw.mp4", "vf", "ass=x", "g.mp4", "f.mp4")
    assert cmd.count("-i") == 1 and cmd[-1] == "f.mp4" and "g.mp4" in cmd


def test_default_colour_settings_do_not_add_an_eq_filter_but_changes_do():
    from app.services.visual_effects import build_visual_filter
    assert "eq=" not in build_visual_filter("youtube", 0.0, 1.0, 1.0, True)
    assert "eq=brightness=0.1" in build_visual_filter("youtube", 0.1, 1.0, 1.0, True)
    assert "eq=" in build_visual_filter("youtube", 0.0, 1.2, 1.0, False)


def test_a_good_middle_frame_needs_only_one_read(tmp_path, monkeypatch):
    reads = []
    good = __import__("numpy").arange(96 * 54, dtype="float32") % 255

    def fake(path, at, ffmpeg):
        reads.append(at)
        return good
    monkeypatch.setattr(sr, "_gray_frame", fake)
    assert sr.frame_problem("x.mp4", 2.0, 4.0) is None and len(reads) == 1


def test_a_dark_middle_frame_triggers_the_other_samples_and_a_bright_one_saves_the_clip(monkeypatch):
    np = __import__("numpy")
    dark, bright = np.zeros(5184, dtype="float32"), (np.arange(5184, dtype="float32") % 255)
    frames = {5.0: dark, 2.1: bright, 7.8: dark}                     # start=2.0, duration=6.0 -> mid 5.0, first 2.1, last 7.8
    monkeypatch.setattr(sr, "_gray_frame", lambda path, at, ffmpeg: frames[round(at, 1)])
    assert sr.frame_problem("x.mp4", 2.0, 6.0) is None               # a fade-in clip with a good frame is kept
    frames[2.1] = dark
    assert sr.frame_problem("x.mp4", 2.0, 6.0) == "black"


def frame_count(path):
    return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                               "stream=nb_read_frames", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip())


def test_zoom_filter_ramps_over_this_scene_only():
    f = sr.zoom_filter(5.0)
    assert "on/120" in f and "zoompan" in f and "s=1080x1920" in f
    assert "on/24" in sr.zoom_filter(1.0)


def test_a_zoomed_scene_keeps_its_exact_length_and_frame_count(tmp_path):
    src, dst = tmp_path / "s.mp4", tmp_path / "z.mp4"
    make_clip(src, 8)
    sr.render_stock_scene(src, 0.0, 5.0, dst, zoom=True)
    assert frame_count(dst) == 120 and duration(dst) == pytest.approx(5.0, abs=0.05)


def test_many_zoomed_scenes_joined_and_graded_keep_the_voice_length(tmp_path):
    """The regression: a global zoompan over the joined file made the picture ~16 % shorter than the audio."""
    src = tmp_path / "s.mp4"
    make_clip(src, 9)
    paths, total = [], 0.0
    for i in range(14):
        dur = 4.0 + (i % 3) * 0.5
        total += dur
        p = tmp_path / f"scene_{i:03d}.mp4"
        sr.render_stock_scene(src, 0.0, dur, p, zoom=True)
        paths.append(p)
    lst = tmp_path / "l.txt"
    lst.write_text("\n".join(f"file '{p}'" for p in paths))
    joined = tmp_path / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)],
                   check=True, capture_output=True)
    raw = tmp_path / "raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-f", "lavfi", "-i", f"sine=frequency=300:duration={total}",
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", str(raw)], check=True, capture_output=True)
    from app.services.visual_effects import build_visual_filter
    graded, final = tmp_path / "graded.mp4", tmp_path / "final.mp4"
    encode.grade_and_caption(str(raw), build_visual_filter("youtube", 0.0, 1.0, 1.0, True), "drawbox=x=0:y=1500:w=1080:h=100:color=red@1:t=fill",
                             str(graded), str(final))
    for f in (graded, final):
        v = float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(f)],
                                 capture_output=True, text=True).stdout.strip())
        assert v == pytest.approx(total, abs=0.3), f"{f.name}: picture {v:.1f}s vs voice {total:.1f}s"
    assert "zoompan" not in build_visual_filter("youtube", 0.0, 1.0, 1.0, True)


def test_grade_filter_has_no_aspect_crop_and_skips_default_eq():
    from app.services.visual_effects import build_grade_filter
    assert build_grade_filter() == "unsharp=5:5:0.8:5:5:0.0"
    assert build_grade_filter(0.1, 1.0, 1.0).startswith("eq=brightness=0.1")
    assert "crop" not in build_grade_filter(0.1, 1.2, 0.9)


def test_scene_grade_is_part_of_the_scene_encode(tmp_path):
    import subprocess
    from app.services import scene_render
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:r=24:d=3", "-pix_fmt", "yuv420p", str(src)], check=True)
    dst = tmp_path / "scene.mp4"
    scene_render.render_stock_scene(src, 0.0, 1.0, dst, "ffmpeg", zoom=True, grade="eq=brightness=0.1,unsharp=5:5:0.8:5:5:0.0")
    assert abs(scene_render.probe_duration(dst) - 1.0) < 0.1


def test_caption_only_keeps_picture_and_sound_length_and_copies_graded(tmp_path):
    import subprocess
    from app.services import encode, scene_render
    raw = tmp_path / "raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=1080x1920:r=24:d=2", "-f", "lavfi", "-i", "sine=d=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(raw)], check=True)
    graded, final = tmp_path / "g.mp4", tmp_path / "f.mp4"
    encode.caption_only(str(raw), "drawbox=x=0:y=1500:w=1080:h=200:color=red@1:t=fill", str(graded), str(final), "ffmpeg")
    assert graded.read_bytes() == raw.read_bytes()
    assert abs(scene_render.probe_duration(final) - scene_render.probe_duration(raw)) < 0.15


def test_cached_download_reuses_a_clip(tmp_path, monkeypatch):
    from app.services import stock_footage
    monkeypatch.setattr(stock_footage, "CACHE_DIR", str(tmp_path / "cache"))
    calls = []

    def fake(url, dest):
        calls.append(url)
        open(dest, "wb").write(b"x" * 10)
        return dest
    monkeypatch.setattr(stock_footage, "download_video", fake)
    stock_footage.download_video_cached("42", "http://x/a.mp4", str(tmp_path / "a.mp4"))
    stock_footage.download_video_cached("42", "http://x/a.mp4", str(tmp_path / "b.mp4"))
    assert calls == ["http://x/a.mp4"]            # the second request came from the cache
    assert (tmp_path / "b.mp4").read_bytes() == b"x" * 10


def test_cache_trim_removes_oldest_first(tmp_path):
    import os
    from app.services import stock_footage
    for i, name in enumerate(["old", "mid", "new"]):
        p = tmp_path / f"{name}.mp4"
        p.write_bytes(b"x" * 100)
        os.utime(p, (1000 + i, 1000 + i))
    stock_footage._trim_cache(str(tmp_path), 150)
    assert sorted(f.name for f in tmp_path.iterdir()) == ["new.mp4"]


def test_scenes_never_share_a_clip_while_others_are_free(tmp_path, monkeypatch):
    import threading
    from app.services import scene_render, stock_footage
    monkeypatch.setattr(scene_render, "probe_duration", lambda *a, **k: 10.0)
    monkeypatch.setattr(scene_render, "frame_problem", lambda *a, **k: None)
    monkeypatch.setattr(scene_render, "render_stock_scene", lambda *a, **k: None)
    monkeypatch.setattr(stock_footage, "download_video_cached", lambda cid, url, dest: open(dest, "wb").write(b"x"))
    cands = [{"id": str(n), "link": "u"} for n in range(6)]
    claimed, lock, got = set(), threading.Lock(), []

    def one(i):
        got.append(scene_render.make_scene(i, 2.0, list(cands), tmp_path, claimed, lock, False, "", "ffmpeg", [(0, 0, 0)])[1])
    ts = [threading.Thread(target=one, args=(i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(set(got)) == 6
