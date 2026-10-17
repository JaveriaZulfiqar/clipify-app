"""The pure helpers of scripts/footage_relevance_eval.py (the CLIP/Pexels parts need keys and a model, so they are
exercised by running the script, not here)."""
import importlib.util
import pathlib
import sys

import pytest

pytest.importorskip("httpx")
BACKEND = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
_spec = importlib.util.spec_from_file_location("footage_eval", BACKEND / "scripts" / "footage_relevance_eval.py")
fe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fe)


def test_chunks_are_about_nine_words_and_lose_nothing():
    text = " ".join(f"w{i}" for i in range(40))
    parts = fe.chunks(text)
    assert " ".join(parts) == text
    assert all(len(p.split()) >= 4 for p in parts)


def test_short_tail_is_merged_into_previous_chunk():
    parts = fe.chunks(" ".join(f"w{i}" for i in range(20)))  # 9 + 9 + 2 → tail merged
    assert [len(p.split()) for p in parts] == [9, 11]


def test_bootstrap_interval_contains_the_mean_and_is_ordered():
    diffs = [0.02, 0.03, 0.01, 0.04, -0.01, 0.02, 0.03, 0.05]
    lo, hi = fe.bootstrap_ci(diffs)
    assert lo <= sum(diffs) / len(diffs) <= hi and lo < hi


def test_all_positive_differences_give_a_positive_interval():
    lo, _ = fe.bootstrap_ci([0.05, 0.04, 0.06, 0.05, 0.07, 0.05])
    assert lo > 0
