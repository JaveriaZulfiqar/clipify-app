import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from footage_score import summarise  # noqa: E402


def test_summarise_first_best_and_gain():
    scenes = [{"id": "000", "baseline": [1, 2], "planned": [3, 4, 5]}, {"id": "001", "baseline": [1], "planned": [6]}]
    sims = {"000": {"1": 0.20, "2": 0.30, "3": 0.25, "4": 0.35, "5": 0.15}, "001": {"1": 0.10, "6": 0.20}}
    s = summarise(scenes, sims)
    assert s["baseline"]["mean_first"] == 0.15 and s["baseline"]["mean_best"] == 0.2
    assert s["planned"]["mean_first"] == 0.225 and s["planned"]["mean_best"] == 0.275
    assert s["planned"]["mean_rerank_gain"] == 0.05
    assert s["planned_minus_baseline_first"]["mean"] == 0.075 and s["planned_minus_baseline_first"]["n"] == 2


def test_summarise_ignores_candidates_without_similarity():
    s = summarise([{"id": "0", "baseline": [1, 2], "planned": [3]}], {"0": {"1": 0.2, "3": 0.3}})
    assert s["baseline"]["mean_best"] == 0.2 and s["baseline"]["scenes"] == 1


def test_spearman_and_picks():
    from footage_rating import picks, spearman
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert spearman([1, 1, 1], [1, 2, 3]) is None
    sc = {"baseline": [1, 2], "planned": [3, 4]}
    assert picks(sc, {"1": .1, "2": .2, "3": .15, "4": .3}) == {"baseline_first": 1, "planned_first": 3, "clip_pick": 4}
