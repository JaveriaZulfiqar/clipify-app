"""Estimates, before publishing, whether a video will do better or worse than its channel usually does.

What it is: a small model (gradient-boosted decision trees, or ridge regression as the plain alternative; trained offline, stored as JSON and
evaluated with plain numpy, no extra libraries on the server) that learns from past videos how a title, the length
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
HASH_BUCKETS = 128
NEAR_BAND = 0.25          # log10 units: within about 1.8x of the channel's typical video counts as "near"
WH_WORDS = ("how", "why", "what", "when", "who", "this", "these", "never", "stop", "secret", "best", "worst")
STOP = {"the", "a", "an", "and", "of", "to", "in", "is", "it", "for", "on", "with", "you", "your", "i", "my", "this", "that"}

BASE_FEATURES = [
    "words", "chars", "has_number", "has_question", "has_exclaim", "upper_ratio", "hashtags", "emoji",
    "duration_min", "duration_min_sq", "hour_sin", "hour_cos", "weekend",
    "caps_words", "has_separator", "has_colon", "has_year", "number_log", "has_vs", "how_to", "avg_word_len", "has_quote", "weekday",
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
        sum(1 for w in re.findall(r"[A-Za-z']+", t) if len(w) > 1 and w.isupper()), float(bool(re.search(r"[|()\[\]]", t))),
        float(":" in t), float(bool(re.search(r"\b(19|20)\d\d\b", t))),
        math.log10(1 + max([int(n) for n in re.findall(r"\d{1,6}", t)] or [0])), float(bool(re.search(r"\bvs\.?\b", t.lower()))),
        float(t.lower().startswith("how to")), (sum(len(w) for w in words) / len(words)) if words else 0.0,
        float(bool(re.search(r"[\"“”]", t))), -1.0 if weekday is None else float(weekday),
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


def _group(name: str) -> str:
    if name.startswith("word#"):
        return "the words in the title"
    if name.startswith("duration"):
        return "the length"
    if name in ("hour_sin", "hour_cos", "weekend", "weekday"):
        return "the posting time"
    return "the style of the title"


def tree_predict(tree: dict, x: np.ndarray) -> float:
    """Walks one exported tree: leaf when feature index is -1; go left when x[feature] <= threshold."""
    f, t, l, r, v = tree["f"], tree["t"], tree["l"], tree["r"], tree["v"]
    n = 0
    while f[n] >= 0:
        n = l[n] if x[f[n]] <= t[n] else r[n]
    return v[n]


class Model:
    def __init__(self, data: dict):
        self.data = data
        self.kind = data.get("kind", "ridge")
        self.mean = np.array(data["mean"])
        if self.kind == "ridge":
            self.w = np.array(data["weights"])
            self.b = float(data["intercept"])
            self.std = np.array(data["std"])
        else:
            self.trees = data["trees"]
            self.baseline = float(data["baseline"])
        names = feature_names()
        self.quantiles = np.array(data.get("quantiles") or [])
        self.ok = len(self.mean) == len(names) and data.get("features", names) == names
        self.groups: dict[str, list[int]] = {}
        for i, n in enumerate(names):
            self.groups.setdefault(_group(n), []).append(i)

    def raw(self, x: np.ndarray) -> float:
        if self.kind == "ridge":
            return float(self.b + (((x - self.mean) / self.std) * self.w).sum())
        return self.baseline + sum(tree_predict(t, x) for t in self.trees)

    def predict(self, title: str, duration_s: float | None, hour: int | None = None, weekday: int | None = None) -> dict:
        x = extract(title, duration_s, hour, weekday)
        if duration_s is None:
            # The training data (2019) holds almost no vertical short-form video, so what it says about length does not carry over.
            # With no length given, length is set to its typical value: the estimate then compares titles and timing only.
            cols = self.groups["the length"]
            x[cols] = self.mean[cols]
        lift = self.raw(x)
        # What moved the estimate: each group of features is replaced in turn by its typical value and the change is measured.
        effects = []
        for name, cols in self.groups.items():
            if name == "the posting time" and hour is None and weekday is None:
                continue
            y = x.copy()
            y[cols] = self.mean[cols]
            effects.append((lift - self.raw(y), name))
        effects.sort(key=lambda e: -abs(e[0]))
        reasons = [{"factor": name, "effect": "up" if eff > 0 else "down"} for eff, name in effects[:3] if abs(eff) > 0.02]
        percentile = None
        if len(self.quantiles) == 101:
            percentile = int(round(float(np.searchsorted(self.quantiles, lift)) ))   # 0-100: share of tested videos with a lower score
        return {"available": True, "bucket": bucket(lift), "lift_log10": round(lift, 3), "factor_vs_usual": round(10 ** lift, 2),
                "percentile": percentile,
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
        "caps_words": "words in capitals", "has_separator": "a | or bracket in the title", "has_colon": "a colon in the title",
        "has_year": "a year in the title", "number_log": "the size of the number in the title", "has_vs": "a 'vs' in the title",
        "how_to": "a 'how to' title", "avg_word_len": "the length of the words", "has_quote": "quotation marks", "weekday": "the day of the week",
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
            m = Model(json.loads(p.read_text()))
            _cached["model"] = m if m.ok else None
        except Exception:  # noqa: BLE001
            return None
        _cached["key"] = (str(p), mtime)
    return _cached.get("model")


def predict(title: str, duration_s: float | None, hour: int | None = None, weekday: int | None = None) -> dict:
    m = load_model()
    if m is None:
        return {"available": False, "reason": "No trained model yet. It needs a table of past videos (see backend/scripts/train_performance_model.py)."}
    return m.predict(title, duration_s, hour, weekday)


def export_sklearn_gbt(model) -> dict:
    """Plain-JSON form of a fitted sklearn HistGradientBoostingRegressor (single output), used by scripts/train_performance_model.py."""
    trees = []
    for stage in model._predictors:
        nodes = stage[0].nodes
        trees.append({
            "f": [int(n["feature_idx"]) if not n["is_leaf"] else -1 for n in nodes],
            "t": [float(n["num_threshold"]) for n in nodes],
            "l": [int(n["left"]) for n in nodes], "r": [int(n["right"]) for n in nodes],
            "v": [float(n["value"]) for n in nodes],
        })
    return {"kind": "gbt", "baseline": float(np.ravel(model._baseline_prediction)[0]), "trees": trees}
