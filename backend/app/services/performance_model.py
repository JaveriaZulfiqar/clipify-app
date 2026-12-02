"""Estimates, before publishing, whether a video will do better or worse than its channel usually does.

What it is: a small ridge-regression model (plain numpy, weights stored as JSON) that learns from past videos how a title, the length
and the posting time relate to views *relative to the channel's own typical video*. Predicting relative to the channel removes the
biggest unknown (how large the channel is), so it can be trained on many channels and used on yours.
What it is not: a promise. Views depend on things this cannot see (the picture, the first seconds, the algorithm's mood). The output is
"below / near / above your usual" with the factors that pushed it, and it says so when no trained model exists. How good the trained
model is gets measured by `scripts/train_performance_model.py` (held-out channels against a do-nothing baseline) and is stored in the
model file next to the weights, never assumed.
"""
import json
import math
import os
import re
from pathlib import Path

import numpy as np

MODEL_PATH = Path(os.getenv("PERFORMANCE_MODEL_PATH", str(Path(__file__).resolve().parent.parent / "assets" / "performance_model.json")))
HASH_BUCKETS = 64
NEAR_BAND = 0.25          # log10 units: within about 1.8x of the channel's typical video counts as "near"
WH_WORDS = ("how", "why", "what", "when", "who", "this", "these", "never", "stop", "secret", "best", "worst")
STOP = {"the", "a", "an", "and", "of", "to", "in", "is", "it", "for", "on", "with", "you", "your", "i", "my", "this", "that"}

BASE_FEATURES = [
    "words", "chars", "has_number", "has_question", "has_exclaim", "upper_ratio", "hashtags", "emoji",
    "duration_min", "duration_min_sq", "hour_sin", "hour_cos", "weekend",
] + [f"starts_{w}" for w in WH_WORDS]


def _hash(word: str) -> int:
    h = 2166136261
    for ch in word.encode():
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return h % HASH_BUCKETS


def feature_names() -> list[str]:
    return BASE_FEATURES + [f"word#{i}" for i in range(HASH_BUCKETS)]


def extract(title: str, duration_s: float | None, hour: int | None = None, weekday: int | None = None) -> np.ndarray:
    """Feature vector (before standardising) for one video. Missing duration/time use neutral values."""
    t = (title or "").strip()
    words = re.findall(r"[A-Za-z0-9']+", t.lower())
    letters = [c for c in t if c.isalpha()]
    d = (duration_s or 30.0) / 60.0
    h = 12 if hour is None else int(hour) % 24
    first = words[0] if words else ""
    vec = [
        len(words), len(t), float(bool(re.search(r"\d", t))), float("?" in t), float("!" in t),
        (sum(c.isupper() for c in letters) / len(letters)) if letters else 0.0,
        len(re.findall(r"#\w+", t)), len(re.findall(r"[\U0001F300-\U0001FAFF☀-➿]", t)),
        d, d * d, math.sin(2 * math.pi * h / 24), math.cos(2 * math.pi * h / 24), float(weekday in (5, 6)),
    ] + [float(first == w) for w in WH_WORDS]
    bag = np.zeros(HASH_BUCKETS)
    for w in set(words):
        if w not in STOP and len(w) > 2:
            bag[_hash(w)] = 1.0
    return np.concatenate([np.array(vec, dtype=float), bag])


def bucket(lift: float, band: float = NEAR_BAND) -> str:
    return "above" if lift > band else "below" if lift < -band else "near"


def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """Standardises X, fits ridge. Returns (weights in standardised space, intercept, mean, std)."""
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std < 1e-9] = 1.0
    Z = (X - mean) / std
    b = float(y.mean())
    w = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ (y - b))
    return w, b, mean, std


def spearman(a: np.ndarray, b: np.ndarray) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = np.argsort(np.argsort(a)).astype(float), np.argsort(np.argsort(b)).astype(float)
    if ra.std() == 0 or rb.std() == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


class Model:
    def __init__(self, data: dict):
        self.data = data
        self.w = np.array(data["weights"])
        self.b = float(data["intercept"])
        self.mean, self.std = np.array(data["mean"]), np.array(data["std"])

    def predict(self, title: str, duration_s: float | None, hour: int | None = None, weekday: int | None = None) -> dict:
        x = extract(title, duration_s, hour, weekday)
        z = (x - self.mean) / self.std
        contrib = z * self.w
        lift = float(self.b + contrib.sum())
        names = feature_names()
        order = np.argsort(-np.abs(contrib))
        reasons = [{"factor": _describe(names[i], x[i]), "effect": "up" if contrib[i] > 0 else "down"} for i in order[:3] if abs(contrib[i]) > 0.01]
        return {"available": True, "bucket": bucket(lift), "lift_log10": round(lift, 3), "factor_vs_usual": round(10 ** lift, 2),
                "reasons": reasons, "evaluation": self.data.get("evaluation")}


def _describe(name: str, value: float) -> str:
    if name.startswith("word#"):
        return "the words in the title"
    if name.startswith("starts_"):
        return f'the title opens with "{name[7:]}"'
    return {
        "words": f"{int(value)} words in the title", "chars": f"{int(value)} characters in the title",
        "has_number": "a number in the title" if value else "no number in the title",
        "has_question": "a question in the title" if value else "no question in the title",
        "has_exclaim": "an exclamation mark" if value else "no exclamation mark",
        "upper_ratio": "how much of the title is capitals", "hashtags": f"{int(value)} hashtags", "emoji": f"{int(value)} emoji",
        "duration_min": f"a length of {value * 60:.0f} s", "duration_min_sq": "the length",
        "hour_sin": "the posting hour", "hour_cos": "the posting hour", "weekend": "posting on a weekend" if value else "posting on a weekday",
    }.get(name, name)


_cached: dict = {}


def load_model(path: Path | None = None) -> Model | None:
    p = Path(path or MODEL_PATH)
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return None
    if _cached.get("key") != (str(p), mtime):
        try:
            _cached["model"] = Model(json.loads(p.read_text()))
        except Exception:  # noqa: BLE001
            return None
        _cached["key"] = (str(p), mtime)
    return _cached["model"]


def predict(title: str, duration_s: float | None, hour: int | None = None, weekday: int | None = None) -> dict:
    m = load_model()
    if m is None:
        return {"available": False, "reason": "No trained model yet. It needs a table of past videos (see backend/scripts/train_performance_model.py)."}
    return m.predict(title, duration_s, hour, weekday)
