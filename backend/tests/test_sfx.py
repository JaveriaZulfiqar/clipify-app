"""Sound effects on scene cuts: where they go, how loud they are, and that a real mix keeps the voice's length."""
import pathlib
import shutil
import subprocess
import sys

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import sfx  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def test_effects_go_on_every_cut_except_the_first_scene():
    assert sfx.cut_times([0.0, 3.0, 6.5, 9.0]) == [3.0, 6.5, 9.0]
    assert sfx.cut_times([0.0]) == []
    assert sfx.cut_times([]) == []


def test_cuts_closer_than_the_minimum_gap_share_one_effect():
    assert sfx.cut_times([0.0, 3.0, 3.4, 7.0]) == [3.0, 7.0]


def test_every_listed_effect_has_a_file_and_loads():
    assert {s["key"] for s in sfx.available()} == sfx.SFX_KEYS
    for key in sfx.SFX_KEYS:
        e = sfx.load_effect(key)
        assert 0.05 < len(e) / sfx.SR < 1.5
        assert 0.3 < float(np.max(np.abs(e))) <= 0.75, "files are normalised to about -3 dBFS"


def test_unknown_effect_is_refused():
    with pytest.raises(ValueError):
        sfx.load_effect("../../etc/passwd")


def test_track_is_as_long_as_the_voice_and_silent_where_there_is_no_cut():
    track = sfx.build_track([2.0], 5.0, "pop", 100)
    assert len(track) == int(5.0 * sfx.SR)
    assert float(np.max(np.abs(track[: int(1.8 * sfx.SR)]))) == 0.0
    assert float(np.max(np.abs(track[int(1.9 * sfx.SR): int(2.2 * sfx.SR)]))) > 0.05


def test_volume_scales_the_effect_and_zero_is_silent():
    loud = float(np.max(np.abs(sfx.build_track([1.0], 3.0, "ding", 100))))
    quiet = float(np.max(np.abs(sfx.build_track([1.0], 3.0, "ding", 25))))
    assert quiet == pytest.approx(loud * 0.25, rel=0.02)
    assert float(np.max(np.abs(sfx.build_track([1.0], 3.0, "ding", 0)))) == 0.0
    assert loud <= sfx.MAX_GAIN * 0.75 + 1e-6, "even at 100 % the effect stays under the voice"


def test_an_effect_near_the_end_is_cut_off_not_an_error():
    track = sfx.build_track([2.95], 3.0, "riser", 100)
    assert len(track) == int(3.0 * sfx.SR)


def _tone(path, seconds):
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}", "-c:a", "libmp3lame", str(path)],
                   check=True, capture_output=True)


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


@needs_ffmpeg
def test_real_mix_keeps_the_voice_length_and_adds_sound_at_the_cut(tmp_path):
    voice, out = tmp_path / "voice.mp3", tmp_path / "mixed.mp3"
    _tone(voice, 6)
    ok = sfx.mix_into_voice(str(voice), [0.0, 3.0], 6.0, "hit", 80, str(out), tmp_path)
    assert ok and out.exists()
    assert _duration(out) == pytest.approx(6.0, abs=0.15)
    # Louder around the cut than the same stretch of the plain tone
    def rms(path, start, dur):
        r = subprocess.run(["ffmpeg", "-ss", str(start), "-t", str(dur), "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        return float([l for l in r.splitlines() if "mean_volume" in l][0].split(":")[1].split()[0])
    assert rms(out, 2.9, 0.4) > rms(voice, 2.9, 0.4) + 0.5, "the effect is audible at the cut"
    assert rms(out, 4.8, 0.8) == pytest.approx(rms(voice, 4.8, 0.8), abs=1.5), "far from a cut the voice is unchanged"


@needs_ffmpeg
def test_mix_failure_returns_false_and_leaves_no_output(tmp_path):
    out = tmp_path / "mixed.mp3"
    assert sfx.mix_into_voice(str(tmp_path / "missing.mp3"), [0.0, 3.0], 6.0, "pop", 50, str(out), tmp_path) is False
    assert not out.exists()


def test_nothing_to_do_returns_false_without_touching_ffmpeg(tmp_path):
    assert sfx.mix_into_voice("x.mp3", [0.0], 6.0, "pop", 50, str(tmp_path / "o.mp3"), tmp_path) is False   # a single scene has no cut
    assert sfx.mix_into_voice("x.mp3", [0.0, 3.0], 6.0, "pop", 0, str(tmp_path / "o.mp3"), tmp_path) is False   # volume zero
