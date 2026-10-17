"""Consistency guards used at every stage of the pipeline.

The idea at each AI step is the same: a fixed brief goes in, the output is
checked by plain code (milliseconds, no extra model call), and only a failed
check triggers a retry that names the exact problem. Nothing here adds a model
call to a run that passes its checks.

  script   brief with a priority order -> parse -> clean -> check -> (retry)
  voice    text cleaned for speech before it is synthesised; speed sanity check
  timings  Whisper's words are corrected from the script the voice actually read
  footage  frames are checked for black / blank clips before they are used
  render   a small quality record is stored with every video
"""
import difflib
import re
import subprocess

PROMPT_VERSION = "2026-10-18.1"

LENGTH_MIN_RATIO = 0.85   # of the requested word count
LENGTH_MAX_RATIO = 1.35

NON_LATIN = {
    "urdu", "hindi", "arabic", "persian", "farsi", "bengali", "punjabi", "korean", "japanese", "chinese",
    "russian", "thai", "greek", "tamil", "telugu", "hebrew", "ukrainian",
}

_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u200d\u2B50\u2B06]")
_DIRECTION_WORDS = re.compile(r"\b(music|pause|sfx|sound effect|cut to|b-?roll|beat|transition|fade|on[- ]screen|visual|voice[- ]?over|narrator)\b", re.I)
_PREAMBLE = re.compile(r"^\s*(sure|certainly|here(?:'s| is| are)|okay|ok|of course|absolutely)\b", re.I)


# ------------------------------------------------------------------ script

def clean_topic(topic: str) -> str:
    """One tidy line: no control characters, bounded length."""
    t = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", topic or "")).strip()
    return t[:500]


_FILLER = re.compile(r"(?<![\w-])(?:u+m+|u+h+|e+r+m?|h+m+|a+h+m+)(?![\w-])[,.]?\s*", re.I)


def remove_fillers(text: str) -> str:
    """Drops hesitation sounds ("um", "uh", "er", "hmm") a script can contain, so the voice does not say them (English only). Real words such as "her",
    "ahead" or "umbrella" are untouched because only the whole sound is matched."""
    t = _FILLER.sub("", text or "")
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)       # a removed first word leaves a lower-case start
    return re.sub(r"\s+([,.!?])", r"\1", t).strip()


def speakable(text: str) -> str:
    """Text as it should be read aloud and shown in captions: no markdown,
    stage directions, emoji, hashtags or links."""
    t = text or ""
    # Typographic characters the caption font may lack, or that read badly aloud.
    t = (t.replace("\u2011", "-").replace("\u2010", "-").replace("\u2012", "-").replace("\u2013", "-")
          .replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
          .replace("\u2026", "...").replace("\u00a0", " "))
    t = re.sub(r"\s*\u2014\s*", ", ", t)  # em dash -> a pause
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[[^\]]*\]", "", t)  # [pause], [music]
    t = re.sub(r"\(([^)]*)\)", lambda m: "" if _DIRECTION_WORDS.search(m.group(1)) else m.group(0), t)
    t = re.sub(r"(?<!\w)#\w+", "", t)
    t = _EMOJI.sub("", t)
    t = re.sub(r"(\*\*|__|\*|_{1,2}|`)", "", t)
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*[-•]\s+", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"[ \t]+([.,!?;:])", r"\1", t)  # a removed word can leave " ."
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def parse_labelled(text: str) -> tuple[str, list[str]]:
    """(script, hooks) from the SCRIPT: / HOOK_n: reply — tolerant of a missing
    label or hook instead of slicing at find() == -1."""
    text = text or ""
    m = re.search(r"SCRIPT:\s*(.*?)(?=\n\s*HOOK_1:|\Z)", text, re.S)
    if m:
        body = m.group(1)
    else:
        cut = re.search(r"HOOK_1:", text)
        body = text[: cut.start()] if cut else text
    hooks = [h.strip().strip('"“”') for h in re.findall(r"HOOK_\d:\s*(.*?)(?=\n\s*HOOK_\d:|\Z)", text, flags=re.S)]
    return body.strip(), [h for h in hooks if h][:3]


def _letter_stats(text: str) -> float:
    """Share of letters that are not plain ASCII."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if ord(c) > 127) / len(letters)


def check_script(script: str, hooks: list[str], target_words: int, language: str) -> list[str]:
    """Problems that a rewrite can fix, each phrased as an instruction."""
    problems: list[str] = []
    n = len(script.split())
    if n < 20:
        return ["the script is missing or far too short — write the complete script"]
    if _PREAMBLE.match(script):
        problems.append("remove any introduction such as 'Here is the script' — start directly with the hook")
    if n < target_words * LENGTH_MIN_RATIO:
        problems.append(f"the script has {n} words but needs about {target_words} — add concrete detail and examples")
    elif n > target_words * LENGTH_MAX_RATIO:
        problems.append(f"the script has {n} words but should be about {target_words} — tighten it")
    if len(hooks) != 3:
        problems.append("provide exactly 3 alternative hooks, labelled HOOK_1, HOOK_2, HOOK_3")
    lang = (language or "").strip().lower()
    share = _letter_stats(script)
    if lang in NON_LATIN and share < 0.5:
        problems.append(f"write the script in {language} using its own script, not in English letters")
    elif lang == "english" and share > 0.05:
        problems.append("write the script in English only")
    return problems


# ------------------------------------------------------------------ timings

def _norm(w: str) -> str:
    return re.sub(r"[^\w']", "", (w or "").lower())


def snap_to_script(words, script_text: str, min_ratio: float = 0.6) -> tuple[int, float]:
    """Corrects misheard words IN PLACE using the text the voice actually read.

    Whisper hears the voiceover; the script is what was synthesised, so where
    the two disagree the script is right. A short stretch of heard words
    (up to 4) is replaced by the script words for the same moment, keeping
    Whisper's timings — one-for-one swaps keep each word's own time, and a
    different word count (a name split in two, a hyphenated word) shares the
    stretch's time between the script words by length. Returns (words
    changed, match ratio)."""
    tokens = [t for t in (script_text or "").split() if _norm(t)]
    if not words or not tokens:
        return 0, 0.0
    a = [_norm(w.word) for w in words]
    b = [_norm(t) for t in tokens]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ratio = sm.ratio()
    if ratio < min_ratio:
        return 0, ratio
    clean = lambda t: t.strip("\"*_`")  # noqa: E731
    fixed = 0
    for tag, i1, i2, j1, j2 in reversed(sm.get_opcodes()):  # reversed: edits don't shift earlier indices
        if tag != "replace":
            continue
        n_heard, n_said = i2 - i1, j2 - j1
        if n_heard > 4 or n_said > 4:
            continue
        if n_heard == n_said:
            for k in range(n_heard):
                if difflib.SequenceMatcher(None, a[i1 + k], b[j1 + k]).ratio() >= 0.3:
                    words[i1 + k].word = clean(tokens[j1 + k])
                    fixed += 1
            continue
        if difflib.SequenceMatcher(None, "".join(a[i1:i2]), "".join(b[j1:j2])).ratio() < 0.4:
            continue  # different words entirely: likely drift, don't guess
        t0, t1 = words[i1].start, words[i2 - 1].end
        lengths = [max(len(b[j]), 1) for j in range(j1, j2)]
        total, cur, merged = sum(lengths), t0, []
        for j, n in zip(range(j1, j2), lengths):
            end = cur + (t1 - t0) * n / total
            merged.append(type(words[i1])(clean(tokens[j]), cur, end))
            cur = end
        words[i1:i2] = merged
        fixed += max(n_heard, n_said)
    return fixed, ratio


def fill_missing_tail(words, script_text: str, audio_seconds: float | None) -> int:
    """Appends script words that Whisper dropped at the END of the audio
    (typically a last sentence under the background music), spreading them over
    the stretch of audio after its last heard word. Returns how many were added.
    Skipped unless the stretch is long enough to hold them at a plausible
    speaking rate, so timings are never invented wildly."""
    tokens = [t for t in (script_text or "").split() if _norm(t)]
    if not words or not tokens or not audio_seconds:
        return 0
    a = [_norm(w.word) for w in words]
    b = [_norm(t) for t in tokens]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if sm.ratio() < 0.6:
        return 0
    tag, i1, i2, j1, j2 = sm.get_opcodes()[-1]
    if tag != "insert" or i2 != len(a) or j2 != len(b):
        return 0
    missing = tokens[j1:j2]
    start, end = words[-1].end, audio_seconds - 0.05
    span = end - start
    if not (0.15 * len(missing) <= span <= 0.8 * len(missing)):
        return 0
    lengths = [max(len(_norm(t)), 1) for t in missing]
    total, cur = sum(lengths), start
    for t, n in zip(missing, lengths):
        nxt = cur + span * n / total
        words.append(type(words[-1])(t.strip("\"*_`"), cur, nxt))
        cur = nxt
    return len(missing)


# ------------------------------------------------------------------ footage

def frame_problem(clip) -> str | None:
    """'black' / 'blank' when sampled frames show an unusable clip, else None."""
    try:
        import numpy as np

        d = float(clip.duration or 1.0)
        frames = [clip.get_frame(t) for t in (0.1, d / 2, max(d - 0.2, 0.1))]
        if max(float(np.mean(f)) for f in frames) < 14:
            return "black"
        if all(float(np.std(f)) < 3 for f in frames):
            return "blank"
    except Exception:  # noqa: BLE001 — a check must never fail a render
        return None
    return None


# ------------------------------------------------------------------ audio / render

def probe_duration(path: str) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        return float(out)
    except Exception:  # noqa: BLE001
        return None


def speech_pace_warning(words: int, seconds: float | None) -> str | None:
    """Natural speech runs about 2–3 words a second; far outside that the audio
    is probably cut off, silent in places or garbled."""
    if not seconds or seconds <= 0 or words < 10:
        return None
    wps = words / seconds
    if wps < 1.2:
        return f"voiceover is slow or has long gaps ({wps:.1f} words/s)"
    if wps > 4.6:
        return f"voiceover may be cut short ({wps:.1f} words/s)"
    return None


_SPECIFIC = re.compile(r"\b(?:1[0-9]{3}|20[0-9]{2})\b|\b\d[\d,.]*\s?(?:%|(?:percent|million|billion|thousand|km|kg|miles|degrees)\b)|\b\d{2,}[\d,.]*\b", re.I)


def unverified_specifics(script: str, given: str, limit: int = 8) -> list[str]:
    """Numbers, percentages and years in the script that do not appear in anything the person or a reference supplied.
    The model may have recalled them correctly or invented them; we cannot tell, so they are listed for a human to check."""
    known = re.sub(r"[,\s]", "", given.lower())
    out: list[str] = []
    for m in _SPECIFIC.finditer(script):
        tok = m.group(0).strip()
        digits = re.sub(r"[^\d]", "", tok)
        if len(digits) < 2 or re.sub(r"[,\s]", "", tok.lower()) in known or tok in out:
            continue
        out.append(tok)
        if len(out) >= limit:
            break
    return out
