"""Human ratings for the footage benchmark: make a blind rating page, then analyse the ratings.

    python footage_rating.py make    --freeze DIR --scores result.json [--scenes 60] [--model b32]
        -> DIR/rating_sheet.html (open in a browser, rate, press "Download ratings")  and  DIR/rating_key.json (keep it, do not look)
    python footage_rating.py analyze --freeze DIR ratings_<name>.json [more rating files…] --out report.json

Each scene is shown with every distinct picture that one of three strategies would pick, in random order and without saying which:
  baseline_first : first Pexels result for the old keyword query        (what the pipeline did first)
  planned_first  : first Pexels result for the LLM-planned query        (what it does now)
  clip_pick      : the candidate (from both queries) with the highest CLIP similarity   (the proposed re-ranker)
Rating: 0 = does not match the sentence, 1 = acceptable, 2 = clearly fits. A picture picked by several strategies is shown once.
`analyze` reports the mean human rating per strategy and the Spearman correlation between CLIP similarity and the human rating
(the number that says whether CLIP can stand in for a person at all).
"""
import argparse
import json
import pathlib
import random
import statistics

ARMS = ("baseline_first", "planned_first", "clip_pick")


def spearman(xs: list[float], ys: list[float]) -> float | None:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    if len(xs) < 3:
        return None
    a, b = ranks(xs), ranks(ys)
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    num = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    den = (sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b)) ** 0.5
    return round(num / den, 3) if den else None


def picks(sc: dict, sims: dict[str, float]) -> dict[str, int]:
    pool = [v for v in dict.fromkeys(sc["baseline"] + sc["planned"]) if str(v) in sims]
    out = {}
    if sc["baseline"]:
        out["baseline_first"] = sc["baseline"][0]
    if sc["planned"]:
        out["planned_first"] = sc["planned"][0]
    if pool:
        out["clip_pick"] = max(pool, key=lambda v: sims[str(v)])
    return out


HTML = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Footage rating</title>
<style>body{font:16px system-ui;margin:0;background:#f6f6f4;color:#222}header{position:sticky;top:0;background:#222;color:#fff;padding:10px 16px;display:flex;gap:16px;align-items:center}
main{max-width:1000px;margin:auto;padding:16px}.scene{background:#fff;border-radius:8px;padding:14px;margin:0 0 18px}.say{font-size:18px;margin:0 0 10px}
.row{display:flex;gap:12px;flex-wrap:wrap}.c{width:150px}.c img{width:150px;height:200px;object-fit:cover;border-radius:6px;display:block}
.c button{width:46px;height:36px;margin:4px 2px 0 0;border:1px solid #999;background:#fff;border-radius:6px;cursor:pointer}.c button.on{background:#222;color:#fff}
.done{opacity:.55}</style>
<header><b>Rate how well each picture fits the sentence</b> 0 = no · 1 = acceptable · 2 = clearly fits <span id=n></span><button onclick=dl()>Download ratings</button></header><main id=m></main>
<script>const DATA=__DATA__;let R=JSON.parse(localStorage.getItem('fr')||'{}');
function set(k,v){R[k]=v;localStorage.setItem('fr',JSON.stringify(R));draw()}
function draw(){let h='',d=0,t=0;for(const s of DATA){let all=true;let c='';for(const v of s.items){t++;const k=s.id+'/'+v;if(R[k]!==undefined)d++;else all=false;
c+=`<div class=c><img src="images/${v}.jpg">${[0,1,2].map(x=>`<button class="${R[k]===x?'on':''}" onclick="set('${k}',${x})">${x}</button>`).join('')}</div>`}
h+=`<div class="scene ${all?'done':''}"><p class=say>${s.text}</p><div class=row>${c}</div></div>`}
document.getElementById('m').innerHTML=h;document.getElementById('n').textContent=d+' / '+t}
function dl(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(R)],{type:'application/json'}));a.download='ratings_'+(prompt('Your name (letters only)')||'rater')+'.json';a.click()}draw()</script>"""


def make(args) -> None:
    root = pathlib.Path(args.freeze)
    man = json.loads((root / "manifest.json").read_text())
    sims_all = json.loads(pathlib.Path(args.scores).read_text())["models"][args.model]["sims"]
    rnd = random.Random(7)
    scenes = [s for s in man["scenes"] if s["baseline"] and s["planned"]]
    # keep every kind represented, then fill randomly
    special = [s for s in scenes if s["kind"] != "explainer"]  # poem and story scenes are always included
    rest = [s for s in scenes if s["kind"] == "explainer"]
    chosen = sorted(special + rnd.sample(rest, max(0, min(args.scenes - len(special), len(rest)))), key=lambda s: s["id"])
    page, key = [], {}
    for sc in chosen:
        p = picks(sc, sims_all[sc["id"]])
        items = list(dict.fromkeys(p.values()))
        rnd.shuffle(items)
        page.append({"id": sc["id"], "text": sc["text"], "items": items})
        key[sc["id"]] = {"picks": p, "sims": {str(v): sims_all[sc["id"]].get(str(v)) for v in items}, "kind": sc["kind"]}
    (root / "rating_sheet.html").write_text(HTML.replace("__DATA__", json.dumps(page)))
    (root / "rating_key.json").write_text(json.dumps(key))
    print(f"{len(page)} scenes, {sum(len(p['items']) for p in page)} pictures to rate -> {root / 'rating_sheet.html'}")


def analyze(args) -> None:
    key = json.loads((pathlib.Path(args.freeze) / "rating_key.json").read_text())
    files = [json.loads(pathlib.Path(f).read_text()) for f in args.ratings]
    per_arm = {a: [] for a in ARMS}
    clip, human = [], []
    for sid, k in key.items():
        for vid in k["sims"]:
            rs = [r[f"{sid}/{vid}"] for r in files if f"{sid}/{vid}" in r]
            if not rs:
                continue
            mean = statistics.fmean(rs)
            clip.append(k["sims"][vid]); human.append(mean)
            for arm, v in k["picks"].items():
                if str(v) == vid:
                    per_arm[arm].append(mean)
    out = {"raters": len(files), "pictures_rated": len(human),
           "mean_human_rating_by_strategy": {a: {"n": len(v), "mean": round(statistics.fmean(v), 3) if v else None} for a, v in per_arm.items()},
           "spearman_clip_vs_human": spearman(clip, human)}
    if len(files) > 1:  # do the raters agree with each other?
        pair = [(f"{sid}/{vid}") for sid, k in key.items() for vid in k["sims"]]
        a = [files[0][p] for p in pair if all(p in f for f in files[:2])]
        b = [files[1][p] for p in pair if all(p in f for f in files[:2])]
        out["spearman_rater1_vs_rater2"] = spearman(a, b)
    pathlib.Path(args.out).write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make"); m.add_argument("--freeze", required=True); m.add_argument("--scores", required=True)
    m.add_argument("--scenes", type=int, default=60); m.add_argument("--model", default="b32")
    a = sub.add_parser("analyze"); a.add_argument("--freeze", required=True); a.add_argument("--out", required=True); a.add_argument("ratings", nargs="+")
    ns = ap.parse_args()
    make(ns) if ns.cmd == "make" else analyze(ns)
