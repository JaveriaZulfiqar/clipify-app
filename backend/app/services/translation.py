"""Scene-text translation for cross-language subtitles — lets a video's
captions be in a different language than its voiceover (e.g. a Korean
voice with English captions), set independently in Video Assembly. Uses the
same Groq model already relied on elsewhere (script generation, thumbnail
titles); no new external dependency. Sync (httpx.Client, not AsyncClient) —
called from assemble_video, a plain Celery task function, not an async
route handler.
"""
import os
import re

import httpx

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Same code -> name list as frontend/src/lib/languages.ts, so a subtitle
# language code chosen in Video Assembly reads naturally in the translation
# prompt below rather than asking Groq to "translate into ko".
LANGUAGE_LABELS = {
    "en": "English", "es": "Spanish", "fr": "French", "de": "German",
    "hi": "Hindi", "pt": "Portuguese", "ar": "Arabic", "ja": "Japanese",
    "ko": "Korean", "zh": "Chinese", "ru": "Russian", "it": "Italian",
    "id": "Indonesian", "tr": "Turkish", "ur": "Urdu",
}


def _parse_numbered(text: str, expected: int) -> list[str] | None:
    results: dict[int, str] = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)[.\)]\s*(.*)", line)
        if m:
            results[int(m.group(1))] = m.group(2).strip()
    if len(results) != expected:
        return None
    return [results[i] for i in range(1, expected + 1)]


def translate_lines(lines: list[str], target_language: str) -> list[str]:
    """Translates every line in one batched Groq call (a numbered list in,
    a numbered list out) rather than one request per line — far fewer calls
    for a multi-scene video, and the numbering keeps the model from merging
    or dropping a line. Falls back to the original, untranslated lines on
    any failure (missing key, malformed response, network error, a count
    mismatch in the reply) — captions in the source language beat no
    captions at all, matching this codebase's usual degrade-gracefully
    contract for every optional external call.
    """
    if not lines:
        return []
    if not GROQ_API_KEY:
        return lines

    numbered = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))
    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-120b",
                    "messages": [
                        {"role": "system", "content": (
                            f"Translate each numbered line into {target_language}, preserving meaning and "
                            "tone. Reply with the exact same numbered format — one output line per input "
                            "line, same count and order, no extra commentary, no merged or split lines."
                        )},
                        {"role": "user", "content": numbered},
                    ],
                    "temperature": 0.3,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"].strip()
            translated = _parse_numbered(content, expected=len(lines))
            return translated if translated is not None else lines
    except Exception:
        return lines
