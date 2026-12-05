"""faster-whisper wrapper — produces word-level timestamps from a voiceover
audio file. Used for caption sync (Module 5 FE-2) and scene-cut alignment
(Module 7 FE-1/FE-3). faster-whisper chosen over openai-whisper for CPU
throughput (CTranslate2-based, int8 quantization) — see Phase 2 plan notes.
"""
import os
from dataclasses import dataclass
from functools import lru_cache

# "base" (multilingual), not "base.en" — the English-only variant silently
# mis-transcribes any other language into garbled English-sounding nonsense
# instead of erroring, since it has no other-language vocabulary at all.
# Caught this only once multi-language dubbing (voice.py's LANGUAGE_VOICE_MAP)
# actually produced non-English audio for this same transcription step to
# caption-sync — .en had been silently wrong for that path from day one.
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")


@dataclass
class WordTiming:
    word: str
    start: float
    end: float


@lru_cache(maxsize=1)
def _get_model():
    # Loaded once per worker process and cached — model load itself takes a
    # few seconds, not worth repeating per task. Imported here, not at the top, so code that only needs WordTiming (and its tests)
    # does not need the speech model installed.
    from faster_whisper import WhisperModel
    return WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type=WHISPER_COMPUTE_TYPE)


def transcribe_words(audio_path: str, language: str | None = None) -> list[WordTiming]:
    """`language`, if given, is a short code ("en", "es", "hi", ...) —
    matches voice.py's LANGUAGE_VOICE_MAP codes exactly, so callers that
    know the voiceover's language (assemble_video, via the voice artifact's
    own metadata) can pass it straight through and skip auto-detection.
    None lets faster-whisper detect the language itself — the right choice
    when the language isn't already known, e.g. an arbitrary uploaded video
    in the long-form repurposing flow."""
    model = _get_model()
    segments, _info = model.transcribe(audio_path, word_timestamps=True, language=language)
    words: list[WordTiming] = []
    for segment in segments:
        for w in segment.words:
            words.append(WordTiming(word=w.word.strip(), start=w.start, end=w.end))
    return words
