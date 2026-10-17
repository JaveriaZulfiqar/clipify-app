import shutil
import subprocess

import pytest

from app.services import consistency, delivery as dv, hooks as hk

SCRIPT = ("Octopuses have three hearts, and two of them stop when they swim. Why would evolution allow that? "
          "Swimming is expensive for an animal with no bones. But there is a catch. Crawling uses 100 percent of the circulation, which is a lot! "
          "So the octopus mostly walks. It is a trade between speed and endurance, and endurance wins.")


def test_split_sentences_and_long_sentence_breaks_at_a_clause():
    assert dv.split_sentences("One. Two? Three!") == ["One.", "Two?", "Three!"]
    long = "This is a very long sentence about many things, " + "and it keeps going with more and more words, " * 3 + "until it finally ends."
    parts = dv.split_sentences(long)
    assert len(parts) >= 2 and all(len(p.split()) <= dv.MAX_CLAUSE_WORDS + 6 for p in parts)


def test_plan_assigns_roles_by_what_each_sentence_does():
    segs = dv.plan(SCRIPT)
    roles = [s.role for s in segs]
    assert roles[0] == "hook" and roles[-1] == "close"
    assert "question" in roles and "turn" in roles and "emphasis" in roles
    assert dv.plan("Short opener here. Costs 40 percent more than before. Final words now.")[1].role == "fact"
    hook = segs[0]
    assert hook.rate < 0 and hook.pitch > 0                      # slower and a little higher: emphatic
    close = segs[-1]
    assert close.rate < hook.rate and close.pitch < 0 and close.pause_after == 0.0
    q = next(s for s in segs if s.role == "question")
    assert q.pitch > 0 and q.pause_after >= 0.4                  # lifts, then a beat
    turn_i = roles.index("turn")
    assert segs[turn_i - 1].pause_after >= 0.45                  # a pause before "But ..."


def test_plan_is_deterministic_and_within_safe_ranges_even_when_energetic():
    a, b = dv.plan(SCRIPT, "energetic"), dv.plan(SCRIPT, "energetic")
    assert a == b
    for s in a:
        assert dv.RATE_RANGE[0] <= s.rate <= dv.RATE_RANGE[1]
        assert dv.PITCH_RANGE[0] <= s.pitch <= dv.PITCH_RANGE[1]
        assert dv.VOLUME_RANGE[0] <= s.volume <= dv.VOLUME_RANGE[1]


def test_formal_is_calmer_than_energetic_and_plain_sentences_vary():
    f, e = dv.plan(SCRIPT, "formal"), dv.plan(SCRIPT, "energetic")
    assert sum(abs(s.pitch) for s in f) < sum(abs(s.pitch) for s in e)
    plain = dv.plan("One thing here. Another thing there. A third thing now. Fourth thing too. Fifth one. Sixth line. Seventh ends.")
    assert len({(s.rate, s.pitch) for s in plain if s.role == "normal"}) >= 3


def test_prosody_strings_and_base_settings():
    seg = dv.Segment("x", rate=-6, pitch=4, volume=4)
    assert seg.prosody() == ("-6%", "+4Hz", "+4%")
    assert seg.prosody(base_rate=25, base_pitch=-10) == ("+19%", "-6Hz", "+4%")
    assert dv.parse_percent("-25%") == -25 and dv.parse_percent("+10Hz") == 10 and dv.parse_percent("") == 0


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_join_inserts_the_planned_pauses(tmp_path):
    clips = []
    for i in range(3):
        p = tmp_path / f"c{i}.mp3"
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={300 + 100 * i}:duration=0.5", str(p)], check=True, capture_output=True)
        clips.append(str(p))
    out = tmp_path / "out.mp3"
    dv.join(clips, [0.3, 0.4, 0.0], str(out))
    dur = consistency.probe_duration(str(out))
    assert dur is not None and abs(dur - (1.5 + 0.7)) < 0.2, dur


@pytest.mark.parametrize("hook,expect_weak", [
    ("Octopuses have three hearts, and two stop when they swim.", False),
    ("Why does your phone die faster every year?", False),
    ("You won't believe what this octopus did!", True),
    ("Stop scrolling, this will change everything.", True),
    ("In this video we will talk about octopuses.", True),
    ("Okay, so here is something about octopuses.", True),
    ("THIS is the BIGGEST secret of the ocean", True),
    ("I learned French in a month with this trick.", True),
    ("My morning routine starts at 5 a.m.", True),
    ("Imagine a volcano popping up in the ocean.", False),
    ("Wow! Amazing! Incredible things await!", True),
    ("A very long opening line that rambles on and on about nothing in particular for far too many words indeed", True),
])
def test_weak_hook_detection(hook, expect_weak):
    assert (hk.weak_hook(hook) is not None) == expect_weak


def test_problems_name_the_line_and_check_the_opening_without_a_length_rule():
    out = hk.problems(["Great hook about three hearts.", "You won't believe this!", "Fine one here."], "Stop scrolling. Octopuses are odd.")
    assert len(out) == 2 and "HOOK_2" in out[0] and "opening line" in out[1]
    long_ok = "Octopuses have three hearts and blue blood and nine brains and they can taste with their arms and squeeze through any gap. More follows."
    assert hk.problems(["a b c", "d e f", "g h i"], long_ok) == []      # a long opening sentence alone is not flagged
