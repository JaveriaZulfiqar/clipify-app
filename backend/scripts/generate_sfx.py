"""Writes Clipify's sound-effects set (backend/app/sfx/<key>.wav).

Same rule as the music: every sound is synthesised here from sine waves and filtered noise. There are no samples, recordings or
third-party audio, so nothing can be matched by YouTube Content ID. Run it inside the backend container (numpy is there):

    python scripts/generate_sfx.py [key ...]

Each effect is short, mono, 44.1 kHz, 16-bit, peak-normalised to about -3 dBFS so the volume slider in the app behaves the same
for every effect.
"""
import sys
import wave
import zlib
from pathlib import Path

import numpy as np

SR = 44100
OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "sfx"


def rng_for(key: str) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(key.encode()))


def t_axis(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * SR)) / SR


def fade(sig: np.ndarray, attack: float, release: float) -> np.ndarray:
    n = len(sig)
    a = np.clip(np.arange(n) / SR / max(attack, 1e-4), 0, 1)
    r = np.clip((n / SR - np.arange(n) / SR) / max(release, 1e-4), 0, 1)
    return sig * a * r


def lowpass(x: np.ndarray, cutoff: np.ndarray | float) -> np.ndarray:
    """One-pole low-pass; `cutoff` may be an array (a sweep)."""
    c = np.broadcast_to(np.asarray(cutoff, dtype=float), x.shape)
    alpha = 1 - np.exp(-2 * np.pi * c / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += alpha[i] * (x[i] - acc)
        y[i] = acc
    return y


def highpass(x: np.ndarray, cutoff: np.ndarray | float) -> np.ndarray:
    return x - lowpass(x, cutoff)


def whoosh(rng) -> np.ndarray:
    """Air moving past: noise whose brightness rises then falls, swelling in the middle."""
    t = t_axis(0.55)
    sweep = 300 + 5200 * np.sin(np.pi * t / t[-1]) ** 2
    sig = lowpass(rng.standard_normal(len(t)), sweep)
    return fade(sig * np.sin(np.pi * t / t[-1]) ** 1.5, 0.04, 0.2)


def swipe(rng) -> np.ndarray:
    """A faster, brighter pass that only rises: good for list items."""
    t = t_axis(0.3)
    sweep = 800 + 7000 * (t / t[-1]) ** 2
    sig = highpass(lowpass(rng.standard_normal(len(t)), sweep), 400)
    return fade(sig * (t / t[-1]) ** 0.6, 0.02, 0.09)


def pop(rng) -> np.ndarray:
    t = t_axis(0.16)
    f = 180 + 520 * np.exp(-t * 38)
    sig = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 26)
    return fade(sig, 0.002, 0.05)


def click(rng) -> np.ndarray:
    t = t_axis(0.06)
    sig = highpass(rng.standard_normal(len(t)), 1800) * np.exp(-t * 120) * 0.8 + np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 90) * 0.5
    return fade(sig, 0.0005, 0.02)


def ding(rng) -> np.ndarray:
    """A small bell: a fundamental and inharmonic partials, ringing out."""
    t = t_axis(1.1)
    sig = np.zeros_like(t)
    for ratio, amp, decay in [(1.0, 1.0, 3.2), (2.0, 0.5, 4.5), (2.76, 0.35, 6.0), (5.4, 0.2, 9.0)]:
        sig += amp * np.sin(2 * np.pi * 988 * ratio * t) * np.exp(-t * decay)
    return fade(sig, 0.002, 0.3)


def hit(rng) -> np.ndarray:
    """A low impact for a dramatic beat: pitch-dropping sine plus a burst of dark noise."""
    t = t_axis(0.7)
    f = 48 + 110 * np.exp(-t * 20)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5)
    tail = lowpass(rng.standard_normal(len(t)), 900) * np.exp(-t * 9) * 0.5
    return fade(body + tail, 0.001, 0.25)


def sparkle(rng) -> np.ndarray:
    """A quick rising arpeggio of high bell tones."""
    out = np.zeros(int(0.9 * SR))
    for i, midi in enumerate([84, 88, 91, 96, 100]):
        f = 440 * 2 ** ((midi - 69) / 12)
        note = np.sin(2 * np.pi * f * t_axis(0.45)) * np.exp(-t_axis(0.45) * 7)
        start = int(i * 0.07 * SR)
        out[start:start + len(note)] += note * (0.5 + 0.1 * i)
    return fade(out, 0.002, 0.2)


def riser(rng) -> np.ndarray:
    """Tension that builds for 1.2 s: rising noise and a rising tone."""
    t = t_axis(1.2)
    sweep = 200 + 6000 * (t / t[-1]) ** 2.2
    noise = lowpass(rng.standard_normal(len(t)), sweep)
    tone = np.sin(2 * np.pi * np.cumsum(120 + 700 * (t / t[-1]) ** 2) / SR) * 0.4
    return fade((noise + tone) * (t / t[-1]) ** 1.4, 0.05, 0.03)


EFFECTS = {
    "whoosh": whoosh, "swipe": swipe, "pop": pop, "click": click,
    "ding": ding, "hit": hit, "sparkle": sparkle, "riser": riser,
}


def to_wav(path: Path, sig: np.ndarray) -> None:
    peak = float(np.max(np.abs(sig))) or 1.0
    pcm = np.clip(sig / peak * 0.7, -1, 1)          # about -3 dBFS
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((pcm * 32767).astype("<i2").tobytes())


def main(keys: list[str]) -> None:
    OUT_DIR.mkdir(exist_ok=True)
    for key in keys or EFFECTS:
        if key not in EFFECTS:
            sys.exit(f"unknown effect: {key} (known: {', '.join(EFFECTS)})")
        sig = EFFECTS[key](rng_for(key))
        to_wav(OUT_DIR / f"{key}.wav", sig)
        print(f"{key}.wav  {len(sig) / SR:.2f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
