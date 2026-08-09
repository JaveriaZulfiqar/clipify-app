"""Whisper-aligned scene cuts + pacing rules, keyed off the same 6 script
styles already used in script.py. Cut boundaries always land on a word
boundary (never mid-word) — this is what Module 7 FE-1/FE-2 asks for:
listicle/cash-cow get quick cuts, storytelling gets longer holds.
"""
from dataclasses import dataclass

from app.services.transcription import WordTiming

# Target seconds-per-scene by script style — quick cuts for high-energy/list
# formats, longer holds for narrative formats. A reasonable starting point;
# tune once real render output has been reviewed against actual scripts.
PACING_TARGET_SECONDS = {
    "listicle": 2.5,
    "cash-cow": 2.5,
    "news": 3.5,
    "educational": 4.0,
    "storytelling": 5.0,
    "motivational": 4.0,
}
DEFAULT_PACING_SECONDS = 3.5


@dataclass
class Scene:
    start: float
    end: float
    words: list[WordTiming]


def plan_scenes(words: list[WordTiming], style: str) -> list[Scene]:
    """Group words into scenes, cutting at the nearest word boundary to the
    style's target duration — never mid-word."""
    if not words:
        return []
    target = PACING_TARGET_SECONDS.get(style, DEFAULT_PACING_SECONDS)

    scenes: list[Scene] = []
    current: list[WordTiming] = []
    scene_start = words[0].start

    for w in words:
        current.append(w)
        elapsed = w.end - scene_start
        if elapsed >= target:
            scenes.append(Scene(start=scene_start, end=w.end, words=current))
            current = []
            scene_start = w.end

    if current:
        scenes.append(Scene(start=scene_start, end=current[-1].end, words=current))

    return scenes


def words_to_srt(words: list[WordTiming], group_seconds: float = 2.5) -> str:
    """Group words into short caption cues and render as SRT — burned in by
    visual_effects.py's FFmpeg subtitles filter."""
    if not words:
        return ""

    def fmt(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"

    cues: list[tuple[float, float, str]] = []
    current: list[WordTiming] = []
    cue_start = words[0].start

    for w in words:
        current.append(w)
        if w.end - cue_start >= group_seconds:
            cues.append((cue_start, w.end, " ".join(x.word for x in current)))
            current = []
            cue_start = w.end
    if current:
        cues.append((cue_start, current[-1].end, " ".join(x.word for x in current)))

    lines = []
    for i, (start, end, text) in enumerate(cues, start=1):
        lines.append(str(i))
        lines.append(f"{fmt(start)} --> {fmt(end)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)
