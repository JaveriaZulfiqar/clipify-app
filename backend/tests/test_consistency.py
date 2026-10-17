"""Checks for the pipeline's consistency guards (app/services/consistency.py).
Pure functions only — run with `pytest backend/tests` or `python tests/test_consistency.py`."""
import importlib.util
import pathlib
from dataclasses import dataclass

_spec = importlib.util.spec_from_file_location(
    "consistency", pathlib.Path(__file__).resolve().parent.parent / "app" / "services" / "consistency.py")
c = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c)


@dataclass
class W:
    word: str
    start: float
    end: float


RAW = """SCRIPT:
**Ever wondered** why volcanoes erupt? [pause] Here are facts (upbeat music) you should know #volcano. Visit https://x.com now.

HOOK_1:
"Nobody tells you this."

HOOK_2:
Wait for it.

HOOK_3:
Volcanoes lie."""


def test_parse_and_clean():
    script, hooks = c.parse_labelled(RAW)
    script = c.speakable(script)
    assert "**" not in script and "[pause]" not in script and "#volcano" not in script
    assert "upbeat music" not in script and "http" not in script and " ." not in script
    assert hooks == ["Nobody tells you this.", "Wait for it.", "Volcanoes lie."]


def test_parse_without_labels():
    assert c.parse_labelled("just a script") == ("just a script", [])


def test_typography_is_normalised():
    assert c.speakable("mind‑blowing—really ’hi’") == "mind-blowing, really 'hi'"


def test_length_and_hook_checks():
    long = " ".join(["word"] * 100)
    assert c.check_script(long, ["a", "b", "c"], 100, "English") == []
    assert any("needs about" in p for p in c.check_script(long, ["a", "b", "c"], 200, "English"))
    assert any("tighten" in p for p in c.check_script(long, ["a", "b", "c"], 50, "English"))
    assert any("3 alternative hooks" in p for p in c.check_script(long, ["a"], 100, "English"))
    assert any("introduction" in p for p in c.check_script("Sure, here is it. " + long, ["a", "b", "c"], 100, "English"))


def test_language_check():
    english = " ".join(["word"] * 40)
    urdu = " ".join(["لفظ"] * 40)
    assert any("Urdu" in p for p in c.check_script(english, ["a", "b", "c"], 40, "Urdu"))
    assert c.check_script(urdu, ["a", "b", "c"], 40, "Urdu") == []
    assert any("English only" in p for p in c.check_script(urdu, ["a", "b", "c"], 40, "English"))


def test_snap_fixes_split_and_misheard_words():
    words = [W("landmass,", 0, 1), W("low", 1, 1.4), W("ih.", 1.4, 2), W("Second,", 2, 2.6), W("mind", 2.6, 3), W("-blowing", 3, 3.5), W("facts.", 3.5, 4)]
    fixed, _ = c.snap_to_script(words, "landmass, Lo'ihi. Second, mind-blowing facts.", min_ratio=0.4)
    assert fixed == 4 and [w.word for w in words] == ["landmass,", "Lo'ihi.", "Second,", "mind-blowing", "facts."]
    assert words[1].start == 1 and words[1].end == 2.0  # timings kept


def test_snap_leaves_unrelated_words_alone():
    words = [W("the", 0, 1), W("banana", 1, 2), W("sat", 2, 3), W("here", 3, 4)]
    assert c.snap_to_script(words, "the cat sat here", min_ratio=0.4)[0] == 0
    assert words[1].word == "banana"


def test_snap_skips_when_texts_disagree():
    words = [W("totally", 0, 1), W("different", 1, 2)]
    assert c.snap_to_script(words, "nothing alike whatsoever here")[0] == 0


def test_missing_tail_is_filled():
    words = [W("hello", 0, 1), W("there", 1, 2), W("friend", 2, 3)]
    added = c.fill_missing_tail(words, "hello there friend hit subscribe now", 5.0)
    assert added == 3 and [w.word for w in words][-3:] == ["hit", "subscribe", "now"]
    assert abs(words[-1].end - 4.95) < 0.01 and words[3].start == 3


def test_missing_tail_not_invented_when_implausible():
    words = [W("hello", 0, 1), W("there", 1, 2), W("friend", 2, 3)]
    assert c.fill_missing_tail(words, "hello there friend hit subscribe now", 3.2) == 0   # no room
    assert c.fill_missing_tail(words, "hello there friend hit subscribe now", 30.0) == 0  # far too much room
    assert len(words) == 3


def test_pace_warning():
    assert c.speech_pace_warning(100, 40) is None
    assert "cut short" in c.speech_pace_warning(100, 10)
    assert "slow" in c.speech_pace_warning(100, 100)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_remove_fillers_drops_hesitation_sounds_but_not_real_words():
    from app.services.consistency import remove_fillers
    assert remove_fillers("Um, octopuses have three hearts, uh, and blue blood.") == "Octopuses have three hearts, and blue blood."
    assert remove_fillers("Her umbrella was ahead; hmm, really? Err, maybe.") == "Her umbrella was ahead; really? Maybe."
    assert remove_fillers("Well-known u-turn") == "Well-known u-turn"
    assert remove_fillers("") == ""
