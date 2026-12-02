import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from app.services import performance_model as pm

ROOT = Path(__file__).resolve().parent.parent


def _write_csv(path, planted: bool, channels=30, per=25, seed=0):
    """Synthetic table for testing the TRAINER (not evidence about YouTube): when `planted`, titles with a number get 3x the views."""
    rng = np.random.default_rng(seed)
    words = ["cats", "money", "space", "gym", "code", "food", "sleep", "travel", "music", "art", "tips", "story"]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["channel", "title", "views", "duration_s", "published_at"])
        for c in range(channels):
            base = 10 ** rng.uniform(2, 5)
            for _ in range(per):
                num = rng.random() < 0.5
                title = " ".join(rng.choice(words, 3)) + (" 5 ways" if num else " ways")
                lift = (3.0 if (planted and num) else 1.0) * 10 ** rng.normal(0, 0.15)
                w.writerow([f"ch{c}", title, int(base * lift), 30, "2026-05-04T18:00:00Z"])


def test_feature_vector_has_the_documented_length_and_flags():
    x = pm.extract("5 reasons why you sleep badly?", 40, 18, 5)
    names = pm.feature_names()
    assert len(x) == len(names)
    assert x[names.index("has_number")] == 1 and x[names.index("has_question")] == 1 and x[names.index("weekend")] == 1
    assert pm.extract("", None).shape == x.shape


def test_bucket_edges():
    assert pm.bucket(0.3) == "above" and pm.bucket(-0.3) == "below" and pm.bucket(0.1) == "near"


def test_ridge_recovers_a_linear_relation():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(300, 3))
    y = 2 * X[:, 0] - X[:, 1] + 0.5
    w, b, mean, std = pm.ridge_fit(X, y, 0.1)
    pred = b + ((X - mean) / std) @ w
    assert np.corrcoef(pred, y)[0, 1] > 0.99


def test_trainer_finds_a_planted_signal_and_says_it_beats_the_baseline(tmp_path):
    csv_path, out = tmp_path / "v.csv", tmp_path / "m.json"
    _write_csv(csv_path, planted=True)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "train_performance_model.py"), str(csv_path), "--out", str(out)],
                       capture_output=True, text=True, cwd=ROOT, env={"SECRET_KEY": "x", "PATH": ""})
    assert r.returncode == 0, r.stderr
    data = json.loads(out.read_text())
    assert data["evaluation"]["beats_baseline"] is True
    m = pm.Model(data)
    with_num = m.predict("cats money gym 5 ways", 30, 18, 0)
    without = m.predict("cats money gym ways", 30, 18, 0)
    assert with_num["lift_log10"] > without["lift_log10"] + 0.2
    assert with_num["reasons"] and with_num["evaluation"]["channels"] == 30


def test_trainer_admits_when_there_is_no_signal(tmp_path):
    csv_path, out = tmp_path / "v.csv", tmp_path / "m.json"
    _write_csv(csv_path, planted=False, seed=3)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "train_performance_model.py"), str(csv_path), "--out", str(out)],
                   capture_output=True, text=True, cwd=ROOT, env={"SECRET_KEY": "x", "PATH": ""})
    assert json.loads(out.read_text())["evaluation"]["beats_baseline"] is False


def test_trainer_refuses_too_little_data(tmp_path):
    csv_path, out = tmp_path / "v.csv", tmp_path / "m.json"
    _write_csv(csv_path, planted=True, channels=3, per=10)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "train_performance_model.py"), str(csv_path), "--out", str(out)],
                       capture_output=True, text=True, cwd=ROOT, env={"SECRET_KEY": "x", "PATH": ""})
    assert r.returncode != 0 and not out.exists()


def test_predict_without_a_model_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MODEL_PATH", tmp_path / "nope.json")
    res = pm.predict("anything", 30)
    assert res["available"] is False and "No trained model" in res["reason"]


def test_exported_trees_predict_exactly_like_sklearn():
    sk = pytest.importorskip("sklearn.ensemble")
    rng = np.random.default_rng(5)
    X = rng.normal(size=(400, len(pm.feature_names())))
    y = X[:, 3] * 0.8 - X[:, 20] * 0.5 + rng.normal(scale=0.1, size=400)
    m = sk.HistGradientBoostingRegressor(max_depth=3, max_iter=40, random_state=0).fit(X, y)
    data = pm.export_sklearn_gbt(m)
    data["mean"] = X.mean(axis=0).tolist()
    data["features"] = pm.feature_names()
    mine = pm.Model(data)
    assert mine.ok
    for i in range(0, 400, 40):
        assert abs(mine.raw(X[i]) - float(m.predict(X[i:i + 1])[0])) < 1e-6


def test_a_model_for_other_features_is_refused(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"kind": "ridge", "weights": [0.0], "intercept": 0.0, "mean": [0.0], "std": [1.0]}))
    assert pm.load_model(p) is None
