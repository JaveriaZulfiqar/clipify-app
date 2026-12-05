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
MIN_TAIL_SECONDS = 1.0


@dataclass
class Scene:
    start: float
    end: float
    words: list[WordTiming]


def scene_text(scene: Scene) -> str:
    return " ".join(w.word for w in scene.words)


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
        if scenes and current[-1].end - scene_start < MIN_TAIL_SECONDS:
            # A last word or two left over would flash a new clip for a split second: it joins the scene before instead.
            scenes[-1] = Scene(start=scenes[-1].start, end=current[-1].end, words=scenes[-1].words + current)
        else:
            scenes.append(Scene(start=scene_start, end=current[-1].end, words=current))

    return scenes


def _fmt_srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _render_srt(cues: list[tuple[float, float, str]]) -> str:
    lines = []
    for i, (start, end, text) in enumerate(cues, start=1):
        lines.append(str(i))
        lines.append(f"{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def words_to_srt(words: list[WordTiming], group_seconds: float = 2.5) -> str:
    """Group words into short caption cues and render as SRT — burned in by
    visual_effects.py's FFmpeg subtitles filter."""
    if not words:
        return ""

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

    return _render_srt(cues)


def words_to_word_srt(words: list[WordTiming], max_words_per_cue: int = 2) -> str:
    """Same cue-building shape as words_to_srt, but cuts every N words instead
    of every N seconds — the tight word-by-word/two-word pop-in style shorts
    viewers expect, versus the slower-changing sentence-fragment cues above."""
    if not words:
        return ""

    cues: list[tuple[float, float, str]] = []
    for i in range(0, len(words), max_words_per_cue):
        chunk = words[i:i + max_words_per_cue]
        cues.append((chunk[0].start, chunk[-1].end, " ".join(w.word for w in chunk).upper()))

    return _render_srt(cues)


def scenes_to_srt(scenes: list[Scene], texts: list[str]) -> str:
    """One caption cue per scene, using each scene's own (start, end) but
    caller-supplied text instead of the scene's own words — for translated
    subtitles (translation.py), where the target language's word count and
    order don't line up with the original audio's per-word timings, so
    per-word or per-N-seconds grouping isn't available. Scene boundaries are
    still real (derived from the actual voiceover), just not sub-divided
    within a scene the way same-language captions can be."""
    cues = [(s.start, s.end, text) for s, text in zip(scenes, texts)]
    return _render_srt(cues)
