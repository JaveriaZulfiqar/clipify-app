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

from app.services import llm_provider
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
        response = await llm_provider.post_chat(client, {
            "model": "openai/gpt-oss-120b",
            "messages": [
                {"role": "system", "content": "You are a precise video editor's assistant. Respond only with valid JSON, no prose."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
            "max_tokens": 2048,
        })
        if response.status_code != 200:
            raise RuntimeError(f"Groq API error: {response.text}")
        raw = response.json()["choices"][0]["message"]["content"]

    return _parse_segments(raw, duration)


def clip_command(ffmpeg: str, source: str, start: float, end: float, video_filter: str, out: str, preset: str = "superfast") -> list[str]:
    """One FFmpeg pass per clip: seek, cut, crop to 9:16, sharpen and burn the captions together. It used to be two full encodes
    (cut, then filter), which doubled the wait for every clip. With -ss before -i the cut starts at 0, so captions timed from the
    clip's own start line up."""
    return [ffmpeg, "-y", "-ss", f"{start:.2f}", "-i", source, "-t", f"{max(0.1, end - start):.2f}", "-vf", video_filter,
            "-c:v", "libx264", "-preset", preset, "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]


def group_clips(rows: list[dict]) -> list[dict]:
    """Repurposed clips grouped by the upload they came from, newest upload first. Each row: project_id, title, reason,
    source_start, source_end, batch, file_name, created_at (ISO text). Clips made before batches were recorded share one
    "earlier" group, so nothing the person made goes missing from the page."""
    groups: dict[str, dict] = {}
    for r in rows:
        key = r.get("batch") or "earlier"
        g = groups.setdefault(key, {"batch": key, "file_name": r.get("file_name") or "", "created_at": r.get("created_at") or "", "clips": []})
        if (r.get("created_at") or "") > g["created_at"]:
            g["created_at"] = r.get("created_at") or ""
        g["clips"].append({k: r.get(k) for k in ("project_id", "title", "reason", "source_start", "source_end")})
    for g in groups.values():
        g["clips"].sort(key=lambda c: c.get("source_start") or 0)
    return sorted(groups.values(), key=lambda g: (g["batch"] != "earlier", g["created_at"]), reverse=True)
