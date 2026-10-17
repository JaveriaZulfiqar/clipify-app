"""Non-circular check of CLIP re-ranking: pick the best candidate with one model, judge it with another that never saw the choice.

    python footage_crosscheck.py --freeze DIR --scores result.json [--picker b32] [--judge l14] [--out report.json]

For each scene and candidate pool (keyword results, planned results, both) compare, under the judge model, the picture the
picker model would choose against the first Pexels result (what the pipeline uses). Reports mean gain, a bootstrap 95 % CI
and win/loss counts. Both models are CLIP, so this is evidence of robustness, not of human-perceived relevance.
"""
import argparse
import json
import pathlib
import random
import statistics as st


def boot(d: list[float], n: int = 4000) -> list[float]:
    r = random.Random(0)
    m = sorted(st.fmean(r.choices(d, k=len(d))) for _ in range(n))
    return [round(m[int(.025 * n)], 4), round(m[int(.975 * n)], 4)]


def run(scenes: list[dict], picker: dict, judge: dict) -> dict:
    out = {}
    for pool in ("baseline", "planned", "both"):
        first, pick = [], []
        for sc in scenes:
            ids = list(dict.fromkeys(str(v) for v in (sc["baseline"] + sc["planned"] if pool == "both" else sc[pool])))
            if not ids or not sc["baseline"] or not sc["planned"]:
                continue
            f = str(sc["planned"][0] if pool != "baseline" else sc["baseline"][0])  # the pipeline's own first pick for that query
            p = max(ids, key=lambda v: picker[sc["id"]][v])
            first.append(judge[sc["id"]][f]); pick.append(judge[sc["id"]][p])
        d = [a - b for a, b in zip(pick, first)]
        out[pool] = {"scenes": len(d), "judge_mean_first": round(st.fmean(first), 4), "judge_mean_picked": round(st.fmean(pick), 4),
                     "mean_gain": round(st.fmean(d), 4), "gain_ci95": boot(d), "wins": sum(x > 0 for x in d), "losses": sum(x < 0 for x in d)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", required=True); ap.add_argument("--scores", required=True)
    ap.add_argument("--picker", default="b32"); ap.add_argument("--judge", default="l14"); ap.add_argument("--out", default=None)
    a = ap.parse_args()
    man = json.loads((pathlib.Path(a.freeze) / "manifest.json").read_text())
    sc = json.loads(pathlib.Path(a.scores).read_text())["models"]
    res = {"picker": a.picker, "judge": a.judge, "freeze_complete": man["complete"], "results": run(man["scenes"], sc[a.picker]["sims"], sc[a.judge]["sims"])}
    print(json.dumps(res, indent=1))
    if a.out:
        pathlib.Path(a.out).write_text(json.dumps(res, indent=1))
