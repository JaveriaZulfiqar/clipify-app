"""Cartoon presenter character pack: fixed looks, the same look every time, random as before without a choice."""
import pathlib
import sys

import pytest

pytest.importorskip("PIL")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
# presenter imports lipsync/image_gen, which need no heavy packages at import time
presenter = pytest.importorskip("app.services.presenter")


def test_there_are_six_distinct_characters():
    assert len(presenter.CHARACTERS) == 6
    looks = {(c["skin"], c["hair"], c["shirt"], c["bg"]) for c in presenter.CHARACTERS.values()}
    assert len(looks) == 6


def test_a_character_seed_gives_the_fixed_look_whatever_the_folder_is():
    a = presenter._palette("character:maya", [(1, 1, 1)])
    b = presenter._palette("character:maya", [(2, 2, 2)])
    assert a == b and a[0] == presenter.CHARACTERS["maya"]["skin"]


def test_other_seeds_stay_random_but_repeatable():
    skins = [(255, 224, 200), (241, 194, 160), (198, 150, 110), (141, 100, 70)]
    assert presenter._palette("/tmp/job-1", skins) == presenter._palette("/tmp/job-1", skins)
    seen = {presenter._palette(f"/tmp/job-{i}", skins)[1:3] for i in range(30)}
    assert len(seen) > 3


def test_unknown_character_falls_back_to_random():
    assert presenter._palette("character:nobody", [(9, 9, 9)])[0] == (9, 9, 9)


def test_portrait_with_a_character_writes_a_sidecar_and_is_reproducible(tmp_path):
    p1, p2 = tmp_path / "a" / "portrait.jpg", tmp_path / "b" / "portrait.jpg"
    for p in (p1, p2):
        p.parent.mkdir()
        assert presenter.generate_presenter_portrait("avatar", p, "noor") == p
    assert p1.with_suffix(".character").read_text() == "character:noor"
    assert p1.read_bytes() == p2.read_bytes(), "the same character in two different folders draws the same picture"
    assert presenter._seed_for(str(p1)) == "character:noor"


def test_different_characters_draw_different_pictures(tmp_path):
    outs = []
    for key in ("maya", "omar"):
        p = tmp_path / key / "portrait.jpg"
        p.parent.mkdir()
        presenter.generate_presenter_portrait("avatar", p, key)
        outs.append(p.read_bytes())
    assert outs[0] != outs[1]


def test_no_character_means_no_sidecar_and_the_folder_seed(tmp_path):
    p = tmp_path / "x" / "portrait.jpg"
    p.parent.mkdir()
    presenter.generate_presenter_portrait("avatar", p, None)
    assert not p.with_suffix(".character").exists()
    assert presenter._seed_for(str(p)) == str(p.parent)
