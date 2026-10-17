"""Step 1 of the footage benchmark: collect candidates and freeze them (needs the Pexels and Groq keys, run on the server).

For each scene (9-word chunk of a fixed test script) two search queries are made — the old keyword query and the LLM-planned
one — and the top 10 Pexels video results of each are saved with their preview picture. Everything is written to one folder:

    <out>/manifest.json        scenes, queries, candidate ids in the order Pexels returned them
    <out>/images/<id>.jpg      one preview picture per candidate
    <out>/search_cache.json    raw search results (makes a re-run after a rate limit cheap and identical)
    <out>/plans.json           the planned queries per script (a re-run reuses them instead of asking the LLM again)

Step 2 (footage_score.py) needs only this folder, no keys, so it can run anywhere — e.g. a Kaggle GPU notebook.
Pexels allows 200 requests/hour: if the limit is hit the script stops; run it again later and it continues.
The pictures belong to their photographers (credits are in the manifest): keep the folder private, do not publish it.

    docker compose exec -T -e PYTHONPATH=/app -w /app worker python3 -u scripts/footage_freeze.py --out /tmp/freeze
"""
import argparse
import json
import os
import pathlib
import sys
import time

import httpx

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from app.services import scene_plan, stock_footage  # noqa: E402
from footage_relevance_eval import DATA, PEXELS, chunks  # noqa: E402

K = 10


class RateLimited(Exception):
    pass


def load(path: pathlib.Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path: pathlib.Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False))


def search(client: httpx.Client, cache: dict, query: str) -> list[dict]:
    """Top-K video results (portrait first, like the pipeline); cached by query."""
    q = stock_footage._query_from_text(query)
    if q in cache:
        return cache[q]
    found: list[dict] = []
    for params in ({"orientation": "portrait"}, {}):
        r = client.get(PEXELS, params={"query": q, "per_page": K, **params})
        if r.status_code == 429:
            raise RateLimited()
        time.sleep(0.3)
        if r.status_code == 200 and r.json().get("videos"):
            found = [{"id": v["id"], "image": v["image"], "page": v.get("url"), "credit": (v.get("user") or {}).get("name"),
                      "duration": v.get("duration")} for v in r.json()["videos"][:K] if v.get("image")]
            break
    cache[q] = found
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-scripts", type=int, default=99)
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    cache, plans = load(out / "search_cache.json", {}), load(out / "plans.json", {})
    px = httpx.Client(headers={"Authorization": os.environ["PEXELS_API_KEY"]}, timeout=20)
    web = httpx.Client(follow_redirects=True, timeout=30)

    scenes, videos, limited = [], {}, False
    for s in json.loads(DATA.read_text())[: args.max_scripts]:
        parts = chunks(s["script"])
        if s["topic"] not in plans:
            plan = scene_plan.plan_visuals(parts, s["topic"])
            if plan is None:
                print("scene plan failed, skipping", s["topic"], flush=True)
                continue
            plans[s["topic"]] = [p["query"] for p in plan]
            save(out / "plans.json", plans)
        try:
            for i, part in enumerate(parts):
                qa = stock_footage._query_from_text(part)
                qb = plans[s["topic"]][i] or qa
                cand = {"baseline": search(px, cache, qa), "planned": search(px, cache, qb)}
                save(out / "search_cache.json", cache)
                for lst in cand.values():
                    for v in lst:
                        videos[str(v["id"])] = v
                scenes.append({"id": f"{len(scenes):03d}", "topic": s["topic"], "kind": s.get("kind", "explainer"), "scene": i, "text": part,
                               "query_baseline": qa, "query_planned": qb,
                               "baseline": [v["id"] for v in cand["baseline"]], "planned": [v["id"] for v in cand["planned"]]})
        except RateLimited:
            limited = True
            print("Pexels rate limit reached; stopping. Run again in an hour to continue.", flush=True)
            break
        print(f"{s['topic'][:44]:44} scenes={len(parts)}", flush=True)

    for vid, v in videos.items():
        f = out / "images" / f"{vid}.jpg"
        if not f.exists():
            try:
                r = web.get(v["image"])
                r.raise_for_status()
                f.write_bytes(r.content)
            except Exception as e:  # noqa: BLE001
                print("image failed", vid, str(e)[:60], flush=True)
    for sc in scenes:  # drop candidates whose picture could not be saved
        for key in ("baseline", "planned"):
            sc[key] = [v for v in sc[key] if (out / "images" / f"{v}.jpg").exists()]
    save(out / "manifest.json", {"date": time.strftime("%Y-%m-%d"), "k": K, "plan_version": getattr(scene_plan, "PLAN_VERSION", "?"),
                                 "complete": not limited, "scenes": scenes, "videos": videos})
    print(f"saved {len(scenes)} scenes, {len(videos)} pictures, complete={not limited}", flush=True)


if __name__ == "__main__":
    main()
