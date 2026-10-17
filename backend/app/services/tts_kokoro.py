"""Kokoro-82M (Apache-2.0) as an optional English voice engine that runs on the app server's CPU.

Why it exists: in a blind listening test (3 scripts, 1 listener, docs/evidence/ratings_voice_javeria.json) the Kokoro female voice
`af_heart` scored 4.0 / 5 against 2.7 / 5 for Edge Ava; the Kokoro male voice and Chatterbox scored 1.0-1.7. One listener is an opinion,
not a statistic. Only the female voice is offered. Kokoro has no pitch control, so the pitch setting is ignored with this engine.

Everything here is optional: if torch / kokoro / espeak-ng are missing, `available()` is False and the caller keeps using Edge-TTS.
"""
from __future__ import annotations

import importlib.util
import logging
import threading

log = logging.getLogger(__name__)

VOICE = "af_heart"
SAMPLE_RATE = 24000
PAUSE_SECONDS = 0.22          # between sentences, the same value the Kaggle test used
_lock = threading.Lock()
_pipeline = None


def available() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("torch", "kokoro", "soundfile", "en_core_web_sm"))


def _get_pipeline():
    global _pipeline
    with _lock:
        if _pipeline is None:
            from kokoro import KPipeline
            _pipeline = KPipeline(lang_code="a")
        return _pipeline


def speed_from_setting(speed: str) -> float:
    """The app's speed setting is 0.75 / 1 / 1.25 / 1.5 (strings)."""
    try:
        return min(1.5, max(0.6, float(speed)))
    except (TypeError, ValueError):
        return 1.0


def synthesize(text: str, wav_path: str, speed: float = 1.0) -> float:
    """Speaks `text` into a mono 24 kHz WAV and returns its length in seconds. Blocking: call it with asyncio.to_thread."""
    import numpy as np
    import soundfile as sf

    pipe = _get_pipeline()
    parts = []
    for _gs, _ps, audio in pipe(text, voice=VOICE, speed=speed, split_pattern=r"(?<=[.!?])\s+"):
        a = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio)
        parts += [a.astype(np.float32), np.zeros(int(PAUSE_SECONDS * SAMPLE_RATE), dtype=np.float32)]
    if not parts:
        raise RuntimeError("Kokoro produced no audio")
    wav = np.concatenate(parts)
    sf.write(wav_path, wav, SAMPLE_RATE)
    return len(wav) / SAMPLE_RATE
