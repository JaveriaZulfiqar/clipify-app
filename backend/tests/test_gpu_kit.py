import json
import pathlib
import shutil
import subprocess
import sys

import pytest

KIT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "gpu_kit"
sys.path.insert(0, str(KIT))
import common, make_packs as mp  # noqa: E402


def test_pack_never_splits_a_sentence_and_respects_the_limit():
    text = "One short one. Two is a bit longer than one. Three. Four has more words in it than the others do."
    pieces = common.pack(text, 40)
    assert " ".join(pieces) == text and all(len(p) <= 60 for p in pieces) and len(pieces) >= 3
    assert common.pack("", 40) == []


def test_labels_are_shuffled_but_deterministic():
    assert mp.shuffled_labels(5, "s0") == mp.shuffled_labels(5, "s0")
    assert sorted(mp.shuffled_labels(5, "s0")) == list("ABCDE")
    assert mp.shuffled_labels(5, "s0") != list("ABCDE") or mp.shuffled_labels(5, "s1") != list("ABCDE")


def test_analyze_maps_ratings_back_to_variants():
    key = {"s0": {"A": "edge", "B": "kokoro"}, "s1": {"A": "kokoro", "B": "edge"}}
    r1 = {"s0/A/natural": 4, "s0/B/natural": 2, "s1/A/natural": 2, "s1/B/natural": 4}
    r2 = {"s0/A/natural": 5, "s0/B/natural": 3}
    out = mp.analyze(key, [r1, r2])["natural"]
    assert out["edge"] == {"mean": 4.33, "n": 3} and out["kokoro"] == {"mean": 2.33, "n": 3}
    assert mp.analyze(key, [{"zz/A/natural": 5}]) == {}


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_voice_pack_end_to_end_with_fake_audio(tmp_path):
    work = tmp_path
    (work / "out_voice").mkdir()
    for sid in ("s0", "s1", "s2"):
        for name in ("kokoro_af_heart", "chatterbox_x0.5"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=0.4", str(work / "out_voice" / f"{sid}__{name}.wav")], check=True)
    mp.pack_voice(work, KIT)
    key = json.loads((work / "key_voice.json").read_text())
    assert set(key) == {"s0", "s1", "s2"} and sorted(key["s0"].values()) == ["chatterbox_x0.5", "edge_ava", "kokoro_af_heart"]
    page = (work / "pack_voice" / "index.html").read_text()
    assert "Voice listening test" in page and "kokoro" not in page.lower()          # the page must not reveal which is which
    assert len(list((work / "pack_voice" / "audio").glob("*.mp3"))) == 9


def test_inputs_are_complete_and_scripts_compile():
    assert len(json.loads((KIT / "inputs" / "voice_scripts.json").read_text())["scripts"]) == 3
    assert len(json.loads((KIT / "inputs" / "thumb_topics.json").read_text())["topics"]) == 10
    assert len(list((KIT / "inputs" / "control").glob("*.mp3"))) == 3
    for f in ("tts_kokoro.py", "tts_chatterbox.py", "video_wan.py", "thumb_sdxl.py", "bootstrap.sh"):
        assert (KIT / f).exists()
        if f.endswith(".py"):
            compile((KIT / f).read_text(), f, "exec")
