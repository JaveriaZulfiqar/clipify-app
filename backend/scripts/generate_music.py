"""Writes Clipify's background-music tracks (backend/app/music/<style>.mp3).

Every track is composed and synthesised by this script (additive synthesis,
chord progressions, drum patterns, a seeded melody) — no samples, no
recordings, no third-party audio — so there is nothing for YouTube Content ID
or Facebook rights manager to match against. Run it inside the backend
container (numpy + ffmpeg are there):

    python scripts/generate_music.py [style ...]
"""
import random
import subprocess
import zlib
import sys
from pathlib import Path

import numpy as np

SR = 44100
OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "music"
MINUTES = 2.5

MAJOR = [0, 2, 4, 5, 7, 9, 11]
MINOR = [0, 2, 3, 5, 7, 8, 10]


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def env(n: int, attack: float, release: float, decay: float = 0.0) -> np.ndarray:
    """Attack / (optional exponential decay) / release envelope, n samples."""
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    r = np.clip((n / SR - t) / max(release, 1e-4), 0, 1)
    d = np.exp(-t * decay) if decay else 1.0
    return a * r * d


def tone(freq: float, dur: float, harmonics, attack=0.02, release=0.1, decay=0.0, detune=0.0, vibrato=0.0) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    vib = 1 + vibrato * np.sin(2 * np.pi * 5.2 * t) if vibrato else 1
    out = np.zeros(n)
    for cents in ([0.0] if not detune else [-detune, detune]):
        f = freq * 2 ** (cents / 1200)
        for h, amp in enumerate(harmonics, start=1):
            if f * h < 9000 and amp:
                out += amp * np.sin(2 * np.pi * f * h * t * vib)
    return out * env(n, attack, release, decay) / max(len(harmonics), 1)


PAD = [1, 0.5, 0.33, 0.2, 0.12, 0.07]
STRINGS = [1, 0.7, 0.55, 0.4, 0.3, 0.22, 0.15, 0.1]
PLUCK = [1, 0.6, 0.35, 0.2, 0.1]
EPIANO = [1, 0.25, 0.12, 0.05]
BASS = [1, 0.5, 0.2]


def add(buf: np.ndarray, sig: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(i + len(sig), len(buf))
    buf[i:j] += sig[: j - i] * gain


def kick(vol=1.0, deep=False) -> np.ndarray:
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = (45 if deep else 50) + 90 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * (7 if deep else 11)) * vol


def snare(rng, vol=1.0) -> np.ndarray:
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = noise - np.concatenate([[0], noise[:-1]]) * 0.6  # crude high-pass
    return (noise * np.exp(-t * 22) * 0.6 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5) * vol


def hat(rng, vol=1.0, open_=False) -> np.ndarray:
    n = int((0.25 if open_ else 0.06) * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = noise - np.concatenate([[0], noise[:-1]])
    return noise * np.exp(-t * (14 if open_ else 70)) * vol * 0.5


def clap(rng, vol=1.0) -> np.ndarray:
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = noise - np.concatenate([[0], noise[:-1]]) * 0.8
    burst = np.exp(-t * 35) + 0.7 * np.exp(-np.clip(t - 0.012, 0, None) * 35) * (t > 0.012)
    return noise * burst * vol * 0.45


# name -> composition parameters
STYLES = {
    "ambient": dict(bpm=62, scale=MINOR, root=57, prog=[0, 5, 2, 6], bars=16, pad=PAD, pad_gain=0.9, arp="slow", melody=0.5, drums=None, swell=True),
    "cinematic": dict(bpm=72, scale=MINOR, root=50, prog=[0, 5, 3, 6], bars=16, pad=STRINGS, pad_gain=0.9, arp=None, melody=0.55, drums="cinema", swell=True, bass=True),
    "lofi": dict(bpm=76, scale=MAJOR, root=57, prog=[1, 4, 0, 5], bars=16, pad=EPIANO, pad_gain=0.9, arp="lofi", melody=0.35, drums="lofi", bass=True, crackle=True, seventh=True),
    "upbeat": dict(bpm=120, scale=MAJOR, root=60, prog=[0, 4, 5, 3], bars=16, pad=PAD, pad_gain=0.45, arp="eighth", melody=0.6, drums="four", bass=True),
    "inspiring": dict(bpm=92, scale=MAJOR, root=55, prog=[0, 4, 5, 3], bars=16, pad=PAD, pad_gain=0.6, arp="piano", melody=0.5, drums="soft", bass=True, swell=True),
    "suspense": dict(bpm=68, scale=MINOR, root=45, prog=[0, 0, 5, 4], bars=16, pad=STRINGS, pad_gain=0.8, arp=None, melody=0.15, drums="tick", bass=True, swell=True),
    "chill": dict(bpm=96, scale=MAJOR, root=57, prog=[0, 5, 3, 4], bars=16, pad=PAD, pad_gain=0.7, arp="sixteenth_soft", melody=0.4, drums="shaker", bass=True),
    "happy": dict(bpm=112, scale=MAJOR, root=62, prog=[0, 3, 4, 0], bars=16, pad=PAD, pad_gain=0.35, arp="bounce", melody=0.7, drums="clap", bass=True),
    "corporate": dict(bpm=102, scale=MAJOR, root=55, prog=[0, 5, 3, 4], bars=16, pad=PAD, pad_gain=0.55, arp="eighth_soft", melody=0.45, drums="soft", bass=True),
}


def chord(cfg, degree: int, bar_in_prog: int):
    scale, root = cfg["scale"], cfg["root"]
    idx = [degree, degree + 2, degree + 4] + ([degree + 6] if cfg.get("seventh") else [])
    return [root + scale[i % 7] + 12 * (i // 7) for i in idx]


def compose(name: str, seed: int = 7) -> np.ndarray:
    cfg = STYLES[name]
    rng = np.random.default_rng(zlib.crc32(name.encode()) + seed)
    rnd = random.Random(name + str(seed))
    beat = 60.0 / cfg["bpm"]
    bar = beat * 4
    total = MINUTES * 60
    n = int((total + 3) * SR)
    L, R = np.zeros(n), np.zeros(n)
    pitches_scale = [cfg["root"] + 12 + cfg["scale"][i % 7] + 12 * (i // 7) for i in range(14)]

    def put(sig, at, gain=1.0, pan=0.0):
        add(L, sig, at, gain * (1 - max(pan, 0)))
        add(R, sig, at, gain * (1 + min(pan, 0)))

    n_bars = int(total / bar) + 1
    melody_i = 4
    for b in range(n_bars):
        t0 = b * bar
        degree = cfg["prog"][b % len(cfg["prog"])]
        notes = chord(cfg, degree, b)
        phrase = b // 4  # slowly changing phrases keep it from feeling like a 4-bar loop
        swell = (0.75 + 0.25 * np.sin(b / 6.0)) if cfg.get("swell") else 1.0

        # sustained chord bed
        for k, p in enumerate(notes):
            sig = tone(hz(p - (12 if name in ("cinematic", "suspense") else 0)), bar * 1.05, cfg["pad"], attack=0.35 if name != "lofi" else 0.01,
                       release=0.6, decay=(0.9 if name == "lofi" else 0.0), detune=7 if name != "lofi" else 0, vibrato=0.002 if name in ("cinematic", "suspense", "ambient") else 0)
            put(sig, t0, cfg["pad_gain"] * 0.25 * swell, pan=(k - 1) * 0.25)

        if cfg.get("bass"):
            for q in range(4):
                if name in ("lofi", "chill") and q % 2 == 1:
                    continue
                if name == "suspense" and q != 0:
                    continue
                dur = beat * (3.8 if name in ("suspense", "cinematic") else 0.9)
                put(tone(hz(notes[0] - 24), dur, BASS, attack=0.01, release=0.15, decay=2.0 if name not in ("suspense", "cinematic") else 0.2), t0 + q * beat, 0.5)

        arp = cfg.get("arp")
        if arp:
            steps = {"slow": 2, "lofi": 2, "eighth": 8, "eighth_soft": 8, "piano": 8, "sixteenth_soft": 8, "bounce": 8}[arp]
            for s in range(steps):
                at = t0 + s * bar / steps
                if arp == "lofi" and rnd.random() < 0.35:
                    continue
                if arp == "bounce" and s % 2 == 1:
                    continue
                p = notes[(s * 2 + (s // 3)) % len(notes)] + (12 if s % 4 else 24 if arp == "piano" else 12)
                if arp in ("slow",):
                    sig = tone(hz(p), beat * 4, [1, 0.2, 0.05], attack=0.5, release=1.2)
                    put(sig, at, 0.22, pan=0.3 if s else -0.3)
                else:
                    wave = EPIANO if arp in ("lofi", "piano") else PLUCK
                    sig = tone(hz(p), beat * 1.5, wave, attack=0.005, release=0.1, decay=4.5)
                    put(sig, at, 0.3 if "soft" not in arp else 0.2, pan=(-0.4 if s % 2 else 0.4))

        # melody: seeded random walk on the scale, sparse, on the beat grid
        if cfg["melody"] and b >= 2:
            for q in range(8):
                if rnd.random() > cfg["melody"] * (0.5 if b % 4 == 3 else 1.0):
                    continue
                melody_i = int(np.clip(melody_i + rnd.choice([-2, -1, -1, 0, 1, 1, 2]), 2, 12))
                at = t0 + q * beat / 2
                dur = beat * rnd.choice([0.75, 1.0, 1.5, 2.0])
                wave = PLUCK if name in ("upbeat", "happy", "corporate", "chill") else EPIANO if name in ("lofi", "inspiring") else [1, 0.3, 0.1]
                sig = tone(hz(pitches_scale[melody_i] + 12), dur, wave, attack=0.01 if wave is not PAD else 0.2, release=0.2,
                           decay=3.5 if wave in (PLUCK, EPIANO) else 0.4, vibrato=0.003)
                put(sig, at, 0.26, pan=0.2)

        # drums
        d = cfg.get("drums")
        if d == "four":
            for q in range(4):
                put(kick(0.9), t0 + q * beat, 0.7)
                put(hat(rng, 0.7), t0 + q * beat + beat / 2, 0.35)
            put(clap(rng), t0 + beat, 0.5)
            put(clap(rng), t0 + 3 * beat, 0.5)
        elif d == "clap":
            for q in range(4):
                put(kick(0.8), t0 + q * beat, 0.55) if q in (0, 2) else put(clap(rng), t0 + q * beat, 0.5)
                put(hat(rng, 0.6), t0 + q * beat + beat / 2, 0.3)
        elif d == "soft":
            put(kick(0.7), t0, 0.5)
            put(kick(0.6), t0 + 2.5 * beat, 0.4)
            put(snare(rng, 0.6), t0 + beat, 0.28)
            put(snare(rng, 0.6), t0 + 3 * beat, 0.28)
            for q in range(8):
                put(hat(rng, 0.5), t0 + q * beat / 2, 0.22)
        elif d == "lofi":
            swing = beat / 6
            put(kick(0.7), t0, 0.55)
            put(kick(0.6), t0 + 2.5 * beat, 0.45)
            put(snare(rng, 0.7), t0 + beat, 0.32)
            put(snare(rng, 0.7), t0 + 3 * beat, 0.32)
            for q in range(8):
                put(hat(rng, 0.5), t0 + q * beat / 2 + (swing if q % 2 else 0), 0.2 if q % 2 else 0.28)
        elif d == "shaker":
            put(kick(0.6), t0, 0.4)
            put(kick(0.5), t0 + 2 * beat, 0.3)
            for q in range(8):
                put(hat(rng, 0.5), t0 + q * beat / 2, 0.16)
        elif d == "tick":
            for q in range(4):
                put(hat(rng, 0.7), t0 + q * beat, 0.2)
            put(kick(0.9, deep=True), t0, 0.5)
        elif d == "cinema":
            put(kick(1.0, deep=True), t0, 0.8)
            if b % 2 == 1:
                put(kick(0.9, deep=True), t0 + 2 * beat, 0.6)
            if b % 4 == 3:
                for q in range(8):
                    put(snare(rng, 0.5), t0 + q * beat / 2, 0.08 + 0.025 * q)

    mono_bed = (L + R) / 2
    if name == "lofi" or cfg.get("crackle"):
        crackle = (rng.random(n) > 0.9993).astype(float) * rng.standard_normal(n) * 0.25
        L, R = L + crackle * 0.4, R + crackle * 0.4
    out = np.stack([L, R], axis=1)[: int(total * SR)]
    peak = np.abs(out).max() or 1.0
    out = out / peak * 0.85
    fade = int(0.04 * SR)
    out[:fade] *= np.linspace(0, 1, fade)[:, None]
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out.astype(np.float32)


FINISH = {  # ffmpeg polish per style: tone, space, level
    "ambient": "lowpass=f=5000,aecho=0.8:0.8:90|180:0.5|0.35,loudnorm=I=-20:TP=-2",
    "cinematic": "lowpass=f=6500,aecho=0.8:0.85:120|240:0.5|0.3,acompressor=threshold=-18dB:ratio=3,loudnorm=I=-19:TP=-2",
    "lofi": "lowpass=f=3800,highpass=f=60,aecho=0.8:0.6:50:0.25,loudnorm=I=-20:TP=-2",
    "upbeat": "lowpass=f=9000,acompressor=threshold=-16dB:ratio=3,loudnorm=I=-18:TP=-2",
    "inspiring": "lowpass=f=7500,aecho=0.8:0.7:70|140:0.35|0.2,loudnorm=I=-19:TP=-2",
    "suspense": "lowpass=f=4500,aecho=0.8:0.85:150|300:0.5|0.3,loudnorm=I=-21:TP=-2",
    "chill": "lowpass=f=6500,aecho=0.8:0.6:60:0.3,loudnorm=I=-20:TP=-2",
    "happy": "lowpass=f=9500,acompressor=threshold=-16dB:ratio=3,loudnorm=I=-18:TP=-2",
    "corporate": "lowpass=f=8000,aecho=0.8:0.6:60:0.25,loudnorm=I=-19:TP=-2",
}


def render(name: str) -> Path:
    audio = compose(name)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{name}.mp3"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
         "-af", FINISH[name], "-b:a", "128k", str(out)],
        stdin=subprocess.PIPE,
    )
    proc.communicate(audio.tobytes())
    return out


if __name__ == "__main__":
    for style in (sys.argv[1:] or list(STYLES)):
        path = render(style)
        print(style, path.stat().st_size // 1024, "KB", flush=True)
