"""A stalled Edge-TTS request must not hold the voiceover for a minute: a second request is raced against it."""
import asyncio
import os

_real_sleep = asyncio.sleep

from app.routers import voice as v


def _fake(behaviours):
    """Communicate stand-in. Each call to .save() takes the next behaviour: 'stall', 'fail' or 'ok'."""
    calls = []

    class Fake:
        def __init__(self, **kw):
            self.kw = kw

        async def save(self, path):
            b = behaviours[len(calls)] if len(calls) < len(behaviours) else "ok"
            calls.append(b)
            if b == "stall":
                await asyncio.sleep(30)
            if b == "fail":
                raise RuntimeError("no audio")
            with open(path, "wb") as f:
                f.write(b"x" * 2000)

    return Fake, calls


def _run(tmp_path, monkeypatch, behaviours, hedge=0.05):
    fake, calls = _fake(behaviours)
    monkeypatch.setattr(v.edge_tts, "Communicate", lambda **kw: fake(**kw))
    monkeypatch.setattr(v, "HEDGE_AFTER", hedge)
    out = str(tmp_path / "voice.mp3")
    asyncio.run(asyncio.wait_for(v._synthesize("Hello there.", "en-US-AvaMultilingualNeural", "+0%", "+0Hz", out), timeout=10))
    return out, calls


def test_stalled_request_is_beaten_by_the_backup(tmp_path, monkeypatch):
    out, calls = _run(tmp_path, monkeypatch, ["stall", "ok"])
    assert os.path.getsize(out) == 2000
    assert calls == ["stall", "ok"]
    assert sorted(os.listdir(tmp_path)) == ["voice.mp3"]          # no leftover racer files


def test_fast_request_starts_no_backup(tmp_path, monkeypatch):
    out, calls = _run(tmp_path, monkeypatch, ["ok"], hedge=5)
    assert calls == ["ok"] and os.path.getsize(out) == 2000


def test_failed_request_is_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(v.asyncio, "sleep", lambda s: _real_sleep(0))
    out, calls = _run(tmp_path, monkeypatch, ["fail", "ok"], hedge=5)
    assert calls == ["fail", "ok"] and os.path.getsize(out) == 2000


def test_gives_up_after_three_rounds(tmp_path, monkeypatch):
    monkeypatch.setattr(v.asyncio, "sleep", lambda s: _real_sleep(0))
    fake, calls = _fake(["fail"] * 5)
    monkeypatch.setattr(v.edge_tts, "Communicate", lambda **kw: fake(**kw))
    monkeypatch.setattr(v, "HEDGE_AFTER", 5)
    try:
        asyncio.run(v._synthesize("Hello.", "en-US-AvaMultilingualNeural", "+0%", "+0Hz", str(tmp_path / "v.mp3")))
    except RuntimeError as e:
        assert "no audio" in str(e)
    else:
        raise AssertionError("should have raised")
    assert calls == ["fail"] * 3


def test_split_keeps_sentences_whole_and_balances_words():
    text = " ".join(f"This is sentence number {i} with a few extra words in it." for i in range(1, 13))
    parts = v.split_for_parallel(text)
    assert 2 <= len(parts) <= v.PARALLEL_PIECES
    assert " ".join(parts) == text                                # nothing lost, nothing reordered
    assert all(p.rstrip().endswith(".") for p in parts)           # cut only at sentence ends
    sizes = [len(p.split()) for p in parts]
    assert max(sizes) - min(sizes) <= 2 * 11                      # roughly even (sentences are 11 words)


def test_short_or_single_sentence_text_is_not_split():
    assert v.split_for_parallel("Hello there.") == ["Hello there."]
    assert v.split_for_parallel("word " * 80 + "end.") == [("word " * 80 + "end.").strip()]


def test_slow_whole_request_is_beaten_by_the_pieces(tmp_path, monkeypatch):
    text = " ".join(f"Sentence number {i} is here with some more words to speak." for i in range(1, 9))
    state = {"n": 0}

    class Fake:
        def __init__(self, **kw):
            self.text = kw["text"]

        async def save(self, path):
            state["n"] += 1
            if len(self.text.split()) > 40:         # the whole script: served at "real-time" speed
                await asyncio.sleep(30)
            with open(path, "wb") as f:
                f.write(b"x" * 2000)

    joined = {}
    monkeypatch.setattr(v.edge_tts, "Communicate", lambda **kw: Fake(**kw))
    monkeypatch.setattr(v, "HEDGE_AFTER", 0.05)
    monkeypatch.setattr(v, "_join_audio", lambda paths, out: (joined.update(n=len(paths)), open(out, "wb").write(b"y" * 3000)))
    out = str(tmp_path / "voice.mp3")
    asyncio.run(asyncio.wait_for(v._synthesize(text, "en-US-AvaMultilingualNeural", "+0%", "+0Hz", out), timeout=10))
    assert joined["n"] >= 2 and os.path.getsize(out) == 3000
    assert sorted(os.listdir(tmp_path)) == ["voice.mp3"]
