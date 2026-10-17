"""Expressive delivery: make the voiceover rise, fall and breathe like a person instead of reading at one fixed speed.

Why: the free speech service (Edge-TTS) is given the whole script in one call with one speed and pitch, so every sentence
is delivered the same way, and the old clean-up step deleted every pause longer than half a second. The result sounds flat
and rushed. The service has no emotion styles on its free endpoint, so the variation is made here, in plain code:

  1. split the script into sentences (long ones are split again at commas / dashes, where a speaker takes a breath);
  2. give each sentence a delivery from its job in the script: the opening hook is slower, lower and emphatic; a question
     lifts at the end and is followed by a beat; an exclamation is faster and louder; a fact with a number is slowed down
     so it lands; a "but / until / then" turn drops and is preceded by a pause; the closing line is slower and warmer;
     everything else gets small, deterministic variation so no two neighbours sound identical;
  3. speak each sentence separately (rate / pitch / volume are per request), trim each clip's own leading and trailing
     silence, and join them with chosen pauses.
The ranges are capped (speed -15..+12 %, pitch ±10 Hz, volume ±8 %) so the voice cannot turn cartoonish. At intensity 1.0 the
variation was too small to measure; 2.0 gave the most between-phrase pitch and loudness variation in scripts/voice_tune.py. Nothing here is a trained model; it is a heuristic whose effect has to be judged by listening (see
scripts/voice_ab.py for a blind A/B page). If anything fails, the router falls back to the single-call delivery.
"""
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

RATE_RANGE = (-15, 12)       # percent
PITCH_RANGE = (-10, 10)      # Hz
VOLUME_RANGE = (-8, 8)       # percent
DEFAULT_INTENSITY = 2.0      # chosen from measurements (scripts/voice_tune.py): the most between-phrase variation; 1.0 was barely different from flat
MAX_CLAUSE_WORDS = 22        # longer sentences are split at a comma / dash so there is somewhere to breathe
TONE_STRENGTH = {"formal": 0.7, "casual": 1.0, "energetic": 1.25}

_SENT = re.compile(r"(?<=[.!?…])[\"')\]]*\s+")
_CLAUSE = re.compile(r"(?<=[,;:—–])\s+|\s+[—–-]\s+")
_TURN = re.compile(r"^(but|however|yet|until|then|except|still|instead)\b", re.I)
_NUMBER = re.compile(r"\d|\b(percent|million|billion|thousand|hundred)\b", re.I)


@dataclass
class Segment:
    text: str
    role: str = "normal"
    rate: int = 0            # percent change
    pitch: int = 0           # Hz change
    volume: int = 0          # percent change
    pause_after: float = 0.25

    def prosody(self, base_rate: int = 0, base_pitch: int = 0) -> tuple[str, str, str]:
        """Strings in the form Edge-TTS expects ("+4%", "-3Hz", "+0%"), with the person's own speed/pitch added."""
        return (_fmt(self.rate + base_rate, "%"), _fmt(self.pitch + base_pitch, "Hz"), _fmt(self.volume, "%"))


def _fmt(v: int, unit: str) -> str:
    return f"{'+' if v >= 0 else '-'}{abs(int(v))}{unit}"


def _clamp(v: float, lo: int, hi: int) -> int:
    return int(round(max(lo, min(hi, v))))


def split_sentences(text: str) -> list[str]:
    """Sentences, with any over MAX_CLAUSE_WORDS split at the clause break nearest the middle."""
    out: list[str] = []
    for s in (p.strip() for p in _SENT.split(" ".join((text or "").split())) if p.strip()):
        if len(s.split()) <= MAX_CLAUSE_WORDS:
            out.append(s)
            continue
        parts = [p.strip() for p in _CLAUSE.split(s) if p.strip()]
        if len(parts) < 2:
            out.append(s)
            continue
        # greedy: pack clauses into pieces of up to MAX_CLAUSE_WORDS words
        piece = ""
        for p in parts:
            if piece and len((piece + " " + p).split()) > MAX_CLAUSE_WORDS:
                out.append(piece)
                piece = p
            else:
                piece = (piece + " " + p).strip()
        if piece:
            out.append(piece)
    return out


def _role(sentence: str, index: int, total: int) -> str:
    s = sentence.strip()
    if index == 0:
        return "hook"
    if index == total - 1 and total > 2:
        return "close"
    if s.endswith("?"):
        return "question"
    if s.endswith("!"):
        return "emphasis"
    if _TURN.match(s):
        return "turn"
    if s.endswith(("…", "...", ":")):
        return "build"
    if _NUMBER.search(s):
        return "fact"
    return "normal"


# (rate %, pitch Hz, volume %, pause after in seconds) before the tone's strength factor
_DELIVERY = {
    "hook": (-6, 4, 4, 0.45),
    "question": (-2, 6, 2, 0.45),
    "emphasis": (4, 5, 6, 0.30),
    "fact": (-3, 2, 2, 0.30),
    "turn": (-4, -3, 0, 0.30),
    "build": (-3, 2, 1, 0.50),
    "close": (-8, -4, -2, 0.0),
}
_VARIATION = [(0, 0, 0), (2, 2, 1), (-2, -1, 0), (1, 1, 0), (-1, 0, 1)]   # keeps neighbouring plain sentences from sounding alike


def plan(text: str, tone: str = "casual", intensity: float = DEFAULT_INTENSITY) -> list[Segment]:
    """One Segment per spoken piece with its delivery. Deterministic: the same script always gets the same plan."""
    sentences = split_sentences(text)
    k = TONE_STRENGTH.get((tone or "casual").lower(), 1.0) * intensity
    segs: list[Segment] = []
    for i, s in enumerate(sentences):
        role = _role(s, i, len(sentences))
        if role in _DELIVERY:
            r, p, v, pause = _DELIVERY[role]
        else:
            r, p, v = _VARIATION[i % len(_VARIATION)]
            pause = 0.35 if len(s.split()) > 14 else 0.25
        seg = Segment(
            s, role, _clamp(r * k, *RATE_RANGE), _clamp(p * k, *PITCH_RANGE), _clamp(v * k, *VOLUME_RANGE), pause,
        )
        # a sentence that was cut mid-thought (clause split) continues straight on, with just a breath
        if i + 1 < len(sentences) and not re.search(r"[.!?…][\"')\]]*$", s):
            seg.pause_after = 0.12
        segs.append(seg)
    # a turn ("But …") lands harder after a beat: lengthen the pause before it
    for i in range(1, len(segs)):
        if segs[i].role == "turn":
            segs[i - 1].pause_after = max(segs[i - 1].pause_after, 0.45)
    if segs:
        segs[-1].pause_after = 0.0
    return segs


def parse_percent(value: str) -> int:
    m = re.match(r"\s*([+-]?\d+)", value or "")
    return int(m.group(1)) if m else 0


def join(paths: list[str], pauses: list[float], out_path: str, ffmpeg: str = "ffmpeg") -> None:
    """Trims each clip's own leading / trailing silence, then joins them with the planned pauses (len(pauses) == len(paths))."""
    if not paths:
        raise ValueError("nothing to join")
    cmd = [ffmpeg, "-y"]
    for p in paths:
        cmd += ["-i", str(p)]
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.02,areverse,"
            "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04,areverse")
    parts, labels = [], []
    for i in range(len(paths)):
        parts.append(f"[{i}:a]aresample=24000,aformat=channel_layouts=mono,{trim}[c{i}]")
        labels.append(f"[c{i}]")
        gap = pauses[i] if i < len(pauses) else 0.0
        if i < len(paths) - 1 and gap > 0.01:
            parts.append(f"anullsrc=r=24000:cl=mono,atrim=0:{gap:.3f},asetpts=PTS-STARTPTS[g{i}]")
            labels.append(f"[g{i}]")
    parts.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[out]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[out]", out_path]
    subprocess.run(cmd, check=True, capture_output=True)
