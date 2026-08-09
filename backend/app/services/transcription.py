"""faster-whisper wrapper — produces word-level timestamps from a voiceover
audio file. Used for caption sync (Module 5 FE-2) and scene-cut alignment
(Module 7 FE-1/FE-3). faster-whisper chosen over openai-whisper for CPU
throughput (CTranslate2-based, int8 quantization) — see Phase 2 plan notes.
"""
import os
from dataclasses import dataclass
from functools import lru_cache

from faster_whisper import WhisperModel

WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base.en")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")


@dataclass
class WordTiming:
    word: str
    start: float
    end: float


@lru_cache(maxsize=1)
def _get_model() -> WhisperModel:
    # Loaded once per worker process and cached — model load itself takes a
    # few seconds, not worth repeating per task.
    return WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type=WHISPER_COMPUTE_TYPE)


def transcribe_words(audio_path: str) -> list[WordTiming]:
    model = _get_model()
    segments, _info = model.transcribe(audio_path, word_timestamps=True)
    words: list[WordTiming] = []
    for segment in segments:
        for w in segment.words:
            words.append(WordTiming(word=w.word.strip(), start=w.start, end=w.end))
    return words
