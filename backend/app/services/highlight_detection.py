"""Long-form -> shorts repurposing: transcribes an uploaded video with the
same faster-whisper pipeline already used for voiceover captions, then asks
Groq to pick a handful of self-contained, engaging segments — the cheapest
path to "smart" clip selection without a new ML model or a scene-detection
library. This reads the transcript only, it doesn't watch the video, so
results are candidates worth reviewing, not a fully automatic feature.
"""
import json
import os
import re

import httpx

from app.services.transcription import WordTiming

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

MIN_SEGMENT_SECONDS = 15
MAX_SEGMENT_SECONDS = 75


class HighlightSegment:
    def __init__(self, start: float, end: float, title: str, reason: str):
        self.start = start
        self.end = end
        self.title = title
        self.reason = reason


def _transcript_with_timestamps(words: list[WordTiming]) -> str:
    # A [Ns] marker every ~10 words keeps a long video's full transcript
    # compact in the prompt while still giving enough timing resolution to
    # place segment boundaries sensibly.
    parts = []
    for i, w in enumerate(words):
        if i % 10 == 0:
            parts.append(f"[{w.start:.0f}s]")
        parts.append(w.word)
    return " ".join(parts)


def _parse_segments(raw: str, duration: float) -> list[HighlightSegment]:
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if not match:
        return []
    try:
        items = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []

    segments: list[HighlightSegment] = []
    for item in items:
        try:
            start = float(item["start"])
            end = float(item["end"])
            title = str(item.get("title", "")).strip()[:120] or "Repurposed clip"
            reason = str(item.get("reason", "")).strip()
        except (KeyError, TypeError, ValueError):
            continue
        start = max(0.0, start)
        end = min(duration, end)
        length = end - start
        if length < MIN_SEGMENT_SECONDS or length > MAX_SEGMENT_SECONDS + 15:
            continue
        segments.append(HighlightSegment(start=start, end=min(end, start + MAX_SEGMENT_SECONDS), title=title, reason=reason))
    return segments


async def pick_highlight_segments(words: list[WordTiming], max_segments: int = 5) -> list[HighlightSegment]:
    if not words:
        return []
    duration = words[-1].end
    transcript = _transcript_with_timestamps(words)

    prompt = f"""You are editing a long-form video down to its best short-form clips.

Below is a timestamped transcript ([Ns] markers show seconds into the video). The full video is {duration:.0f} seconds long.

Pick up to {max_segments} self-contained segments, each {MIN_SEGMENT_SECONDS}-{MAX_SEGMENT_SECONDS} seconds long, that would work as a standalone short-form video — moments with a clear hook, a complete thought, or a strong emotional beat. Segments must not overlap.

Transcript:
{transcript}

Respond ONLY with a JSON array, nothing else, in this exact shape:
[{{"start": <seconds>, "end": <seconds>, "title": "<short catchy title>", "reason": "<one sentence on why this works as a standalone clip>"}}]
"""

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={
                "model": "openai/gpt-oss-120b",
                "messages": [
                    {"role": "system", "content": "You are a precise video editor's assistant. Respond only with valid JSON, no prose."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.4,
                "max_tokens": 2048,
            },
        )
        if response.status_code != 200:
            raise RuntimeError(f"Groq API error: {response.text}")
        raw = response.json()["choices"][0]["message"]["content"]

    return _parse_segments(raw, duration)
