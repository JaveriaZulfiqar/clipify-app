"""Does the footage we pick match what the narration says? — a measurable answer.

Compares two ways of choosing a stock clip for a scene:

  A  baseline : the scene's first six non-stopwords (what the pipeline did before)
  B  planned  : one LLM call writes a visual search query per scene (scene_plan.py, what it does now)

For each scene both queries go to the Pexels video search; the top result's preview picture is scored against the
scene's sentence with CLIP (cosine similarity of text and image embeddings, `openai/clip-vit-base-patch32`).
A random-pairing score (the same sentence against a picture chosen for a different scene) is reported as a floor
so the numbers have a scale.

Honest limits: CLIP similarity is a proxy for "looks relevant", not a human judgement; only the clip's preview frame
is scored; scenes are approximated by 9-word chunks (3.5 s at 2.5 words/s) instead of rendered audio; the planned
queries come from an LLM so a re-run differs a little (every query used is saved in the output file).

Usage (needs GROQ_API_KEY and PEXELS_API_KEY in the environment; secrets are never written to the output):

    pip install torch transformers pillow httpx numpy      # CPU or GPU build of torch
    python backend/scripts/footage_relevance_eval.py --make-scripts      # once: writes the fixed test scripts
    python backend/scripts/footage_relevance_eval.py [--max-scripts 8] [--out docs/evidence/…json]

The same file runs unchanged on a Kaggle GPU notebook (see docs/kaggle/); it prints the device and timings.
"""
import argparse
import io
import json
import os
import pathlib
import platform
import random
import statistics
import sys
import time

import httpx

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # backend/ → `import app.services…`

from app.services import scene_plan, stock_footage  # noqa: E402

DATA = HERE / "data" / "footage_eval_scripts.json"
TOPICS = [
    "Three surprising facts about volcanoes", "Why sleep matters more than the gym for fat loss",
    "The real story of the Titanic's last night", "Five habits that quietly ruin your focus",
    "How black holes actually work", "Morning routine of people who never feel tired",
    "What happened to the Library of Alexandria", "Why your phone battery dies faster every year",
    "The cheapest ways to learn a language fast", "How octopuses think with their arms",
    "Why the ocean is salty", "How vaccines train your immune system",
]
PEXELS = "https://api.pexels.com/videos/search"
CLIP_ID = "openai/clip-vit-base-patch32"
CHUNK_WORDS = 9


# ----------------------------------------------------------------------------- data

def make_scripts() -> None:
    key = os.environ["GROQ_API_KEY"]
    out = []
    for topic in TOPICS:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=60,
            json={"model": "openai/gpt-oss-120b", "temperature": 0.6, "max_tokens": 1500, "messages": [
                {"role": "system", "content": "Write a spoken script for a 30-second vertical video: about 75 words, plain "
                 "sentences, no stage directions, no markdown. Reply with the script only."},
                {"role": "user", "content": f"Topic: {topic}"}]})
        r.raise_for_status()
        out.append({"topic": topic, "script": r.json()["choices"][0]["message"]["content"].strip()})
        print("wrote", topic[:40], flush=True)
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(out, indent=2, ensure_ascii=False))


def chunks(script: str, n: int = CHUNK_WORDS) -> list[str]:
    words = script.split()
    parts = [" ".join(words[i:i + n]) for i in range(0, len(words), n)]
    if len(parts) > 1 and len(parts[-1].split()) < n // 2:
        tail = parts.pop()
        parts[-1] += " " + tail
    return parts


# ----------------------------------------------------------------------------- Pexels

def pexels_previews(client: httpx.Client, query: str, k: int = 3) -> list[str] | None:
    """Preview picture URLs of the top results (portrait first, like the pipeline); None = rate limited."""
    for params in ({"orientation": "portrait"}, {}):
        r = client.get(PEXELS, params={"query": stock_footage._query_from_text(query), "per_page": k, **params})
        if r.status_code == 429:
            return None
        if r.status_code == 200 and r.json().get("videos"):
            return [v["image"] for v in r.json()["videos"][:k] if v.get("image")]
    return []


# ----------------------------------------------------------------------------- CLIP

class Scorer:
    def __init__(self) -> None:
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        t0 = time.time()
        self.model = CLIPModel.from_pretrained(CLIP_ID).to(self.device).eval()
        self.proc = CLIPProcessor.from_pretrained(CLIP_ID)
        self.load_s = time.time() - t0
        self.images_done = 0
        self.embed_s = 0.0

    def text(self, texts: list[str]):
        with self.torch.no_grad():
            x = self.proc(text=texts, return_tensors="pt", padding=True, truncation=True).to(self.device)
            # text tower + projection, spelled out: get_text_features() returns a tensor in older transformers
            # releases and an output object in newer ones.
            e = self.model.text_projection(self.model.text_model(input_ids=x["input_ids"], attention_mask=x["attention_mask"]).pooler_output)
        return self.torch.nn.functional.normalize(e, dim=-1)

    def images(self, images):
        t0 = time.time()
        with self.torch.no_grad():
            x = self.proc(images=images, return_tensors="pt").to(self.device)
            e = self.model.visual_projection(self.model.vision_model(pixel_values=x["pixel_values"]).pooler_output)
        if self.device == "cuda":
            self.torch.cuda.synchronize()
        self.embed_s += time.time() - t0
        self.images_done += len(images)
        return self.torch.nn.functional.normalize(e, dim=-1)


def load_image(client: httpx.Client, url: str):
    from PIL import Image

    r = client.get(url, timeout=20)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGB")


# ----------------------------------------------------------------------------- main

def bootstrap_ci(diffs: list[float], n: int = 2000) -> tuple[float, float]:
    rnd = random.Random(0)
    means = sorted(statistics.fmean(rnd.choices(diffs, k=len(diffs))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-scripts", action="store_true")
    ap.add_argument("--max-scripts", type=int, default=8)
    ap.add_argument("--out", default=None)
    ap.add_argument("--tag", default="", help="label added to the output file name, e.g. planv2")
    args = ap.parse_args()
    if args.make_scripts:
        return make_scripts()

    scripts = json.loads(DATA.read_text())[: args.max_scripts]
    px = httpx.Client(headers={"Authorization": os.environ["PEXELS_API_KEY"]}, timeout=20)
    web = httpx.Client(follow_redirects=True)
    scorer = Scorer()
    search_cache: dict[str, list[str] | None] = {}
    image_cache: dict[str, object] = {}

    def previews(q: str):
        if q not in search_cache:
            search_cache[q] = pexels_previews(px, q)
            time.sleep(0.25)
        return search_cache[q]

    def embed_urls(urls: list[str]):
        todo = [u for u in urls if u not in image_cache]
        imgs, ok = [], []
        for u in todo:
            try:
                imgs.append(load_image(web, u)); ok.append(u)
            except Exception:  # noqa: BLE001
                image_cache[u] = None
        if imgs:
            for u, e in zip(ok, scorer.images(imgs)):
                image_cache[u] = e
        return [image_cache.get(u) for u in urls]

    rows, plan_failures, rate_limited = [], 0, False
    for s in scripts:
        parts = chunks(s["script"])
        plan = scene_plan.plan_visuals(parts, s["topic"])
        if plan is None:
            plan_failures += 1
            print("scene plan failed for", s["topic"][:40], flush=True)
            continue
        text_emb = scorer.text(parts)
        for i, part in enumerate(parts):
            qa = stock_footage._query_from_text(part)
            qb = plan[i]["query"] or qa
            row = {"topic": s["topic"], "scene": i, "text": part, "query_baseline": qa, "query_planned": qb}
            for tag, q in (("baseline", qa), ("planned", qb)):
                urls = previews(q)
                if urls is None:
                    rate_limited = True
                    break
                embs = [e for e in embed_urls(urls) if e is not None]
                sims = [float(text_emb[i] @ e) for e in embs]
                row[f"top1_{tag}"] = sims[0] if sims else None
                row[f"top3_{tag}"] = statistics.fmean(sims) if sims else None
                row[f"url_{tag}"] = urls[0] if urls else None
            if rate_limited:
                break
            rows.append(row)
        print(f"{s['topic'][:40]:40} scenes={len(parts)}", flush=True)
        if rate_limited:
            print("Pexels rate limit reached — stopping early; results cover the scenes done so far.", flush=True)
            break

    both = [r for r in rows if r.get("top1_baseline") is not None and r.get("top1_planned") is not None]
    # floor: the same sentence against a picture picked for a different scene
    rnd = random.Random(1)
    floor = []
    for r in both:
        other = rnd.choice([o for o in both if o is not r and o["url_planned"] != r["url_planned"]] or both)
        t = scorer.text([r["text"]])[0]
        e = embed_urls([other["url_planned"]])[0]
        if e is not None:
            floor.append(float(t @ e))
    diffs = [r["top1_planned"] - r["top1_baseline"] for r in both]
    summary = {
        "scenes_scored": len(both), "scripts_used": len({r["topic"] for r in rows}), "scene_plan_failures": plan_failures,
        "baseline_no_result": sum(1 for r in rows if r.get("top1_baseline") is None),
        "planned_no_result": sum(1 for r in rows if r.get("top1_planned") is None),
        "mean_top1_baseline": statistics.fmean(r["top1_baseline"] for r in both) if both else None,
        "mean_top1_planned": statistics.fmean(r["top1_planned"] for r in both) if both else None,
        "mean_top3_baseline": statistics.fmean(r["top3_baseline"] for r in both) if both else None,
        "mean_top3_planned": statistics.fmean(r["top3_planned"] for r in both) if both else None,
        "mean_random_pair_floor": statistics.fmean(floor) if floor else None,
        "planned_wins": sum(1 for d in diffs if d > 0.005), "baseline_wins": sum(1 for d in diffs if d < -0.005),
        "ties": sum(1 for d in diffs if abs(d) <= 0.005),
        "mean_paired_difference": statistics.fmean(diffs) if diffs else None,
        "paired_difference_95ci_bootstrap": bootstrap_ci(diffs) if len(diffs) > 5 else None,
        "rate_limited": rate_limited,
    }
    runtime = {
        "device": scorer.device, "gpu": scorer.torch.cuda.get_device_name(0) if scorer.device == "cuda" else None,
        "torch": scorer.torch.__version__, "transformers": __import__("transformers").__version__, "python": platform.python_version(), "clip_model": CLIP_ID,
        "model_load_s": round(scorer.load_s, 2), "images_embedded": scorer.images_done,
        "image_embed_total_s": round(scorer.embed_s, 2),
        "images_per_s": round(scorer.images_done / scorer.embed_s, 2) if scorer.embed_s else None,
    }
    result = {"date": time.strftime("%Y-%m-%d"), "scene_plan_version": getattr(scene_plan, "PLAN_VERSION", "1"), "chunk_words": CHUNK_WORDS, "summary": summary, "runtime": runtime, "rows": rows}
    out = pathlib.Path(args.out or HERE.parent.parent / "docs" / "evidence" / f"footage_relevance_{args.tag + '_' if args.tag else ''}{time.strftime('%Y%m%d')}_{scorer.device}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps({"summary": summary, "runtime": runtime}, indent=2))
    print("saved", out)


if __name__ == "__main__":
    main()
