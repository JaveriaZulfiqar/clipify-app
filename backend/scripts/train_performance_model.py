"""Trains the performance model from a CSV of past videos and measures it honestly.

    python scripts/train_performance_model.py videos.csv [--out app/assets/performance_model.json]

CSV columns (header required): channel, title, views, duration_s, published_at (ISO, optional).
  * `channel` is any id that is the same for every video of one channel. Channels with fewer than 5 videos are skipped.
  * Target: log10(views+1) minus the channel's own median log10(views+1): how much better or worse than that channel's usual video.
Where the data comes from is the person's decision: their own channel's numbers (export with scripts/export_own_videos.py) and/or a
dataset they are allowed to use. Check the licence or terms of whatever you use (YouTube's API terms in particular).

Evaluation (printed and stored in the model file): 5-fold cross-validation grouped BY CHANNEL, so a channel is never in both the
training and the test part. Reported next to a baseline that always answers "near the usual". If the model does not beat the
baseline the report says so and the model file is still written with that verdict, so the app can show it plainly.
"""
import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.services import performance_model as pm  # noqa: E402

MIN_PER_CHANNEL = 5


def load_rows(path: str) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                views = float(r["views"])
                title = (r.get("title") or "").strip()
                if views < 0 or not title:
                    continue
                hour = weekday = None
                if r.get("published_at"):
                    raw = r["published_at"].strip()
                    try:
                        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                        hour, weekday = dt.hour, dt.weekday()
                    except ValueError:
                        try:                                   # a date without a time (13/11/2017): the weekday is known, the hour is not
                            weekday = datetime.strptime(raw, "%d/%m/%Y").weekday()
                        except ValueError:
                            pass
                rows.append({"channel": r["channel"], "title": title, "views": views,
                             "duration_s": float(r["duration_s"]) if r.get("duration_s") else None, "hour": hour, "weekday": weekday})
            except (KeyError, ValueError):
                continue
    return rows


def build(rows: list[dict]):
    by_ch: dict[str, list[dict]] = {}
    for r in rows:
        by_ch.setdefault(r["channel"], []).append(r)
    X, y, groups = [], [], []
    for ch, items in by_ch.items():
        if len(items) < MIN_PER_CHANNEL:
            continue
        logs = [np.log10(i["views"] + 1) for i in items]
        med = statistics.median(logs)
        for i, lv in zip(items, logs):
            X.append(pm.extract(i["title"], i["duration_s"], i["hour"], i["weekday"]))
            y.append(lv - med)
            groups.append(ch)
    return np.array(X), np.array(y), np.array(groups)


def cross_validate(X, y, groups, lam: float, folds: int = 5) -> dict:
    chans = sorted(set(groups))
    rng = np.random.default_rng(0)
    rng.shuffle(chans)
    fold_of = {c: i % folds for i, c in enumerate(chans)}
    pred = np.zeros_like(y)
    for k in range(folds):
        test = np.array([fold_of[g] == k for g in groups])
        if test.all() or not test.any():
            continue
        w, b, mean, std = pm.ridge_fit(X[~test], y[~test], lam)
        pred[test] = b + ((X[test] - mean) / std) @ w
    actual_b = [pm.bucket(v) for v in y]
    pred_b = [pm.bucket(v) for v in pred]
    acc = float(np.mean([a == p for a, p in zip(actual_b, pred_b)]))
    base_acc = float(np.mean([a == "near" for a in actual_b]))
    majority = max(set(actual_b), key=actual_b.count)
    return {"lambda": lam, "spearman": pm.spearman(pred, y), "bucket_accuracy": round(acc, 3),
            "baseline_always_near": round(base_acc, 3), "baseline_majority": round(float(np.mean([a == majority for a in actual_b])), 3),
            "rmse": round(float(np.sqrt(np.mean((pred - y) ** 2))), 3), "rmse_baseline_zero": round(float(np.sqrt(np.mean(y ** 2))), 3)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else pm.MODEL_PATH
    rows = load_rows(args[0])
    X, y, groups = build(rows)
    n_ch = len(set(groups))
    print(f"{len(y)} videos from {n_ch} channels (channels with fewer than {MIN_PER_CHANNEL} videos skipped)")
    if len(y) < 200 or n_ch < 10:
        sys.exit("Not enough data to train and test honestly (need at least 200 videos from at least 10 channels). Nothing written.")
    results = [cross_validate(X, y, groups, lam) for lam in (1, 10, 30, 100, 300, 1000)]
    best = min(results, key=lambda r: r["rmse"])
    for r in results:
        print(r)
    # "Beats the baseline" = ranks held-out videos better than chance (Spearman above 0.1) AND has a smaller error than always answering
    # "exactly the channel's usual". Bucket accuracy is printed beside its own baseline but is not the test: with most videos inside
    # the near band, a ranking model can be clearly useful while the three-way label barely moves.
    beats = (best["spearman"] or 0) > 0.1 and best["rmse"] < best["rmse_baseline_zero"]
    verdict = ("The model beats the 'always near' baseline on held-out channels." if beats else
               "The model does NOT clearly beat the baseline on held-out channels: treat its output as weak.")
    print("best:", best, "\n" + verdict)
    w, b, mean, std = pm.ridge_fit(X, y, best["lambda"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "weights": w.tolist(), "intercept": b, "mean": mean.tolist(), "std": std.tolist(), "features": pm.feature_names(),
        "evaluation": {**best, "videos": int(len(y)), "channels": int(n_ch), "beats_baseline": bool(beats), "verdict": verdict,
                       "method": "ridge regression, 5-fold cross-validation grouped by channel"},
    }))
    print("wrote", out)


if __name__ == "__main__":
    main()
