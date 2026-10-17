"""Step 2 of the footage benchmark: score a frozen candidate folder with CLIP. Needs NO API keys, so it runs anywhere
(laptop CPU, Kaggle GPU). Input is the folder made by footage_freeze.py.

For every scene and every candidate picture, the CLIP similarity between the scene's sentence and the picture is computed.
From that (pure arithmetic, see `summarise`):
  first        similarity of the first Pexels result — what the pipeline picks today
  best_of_k    highest similarity among the candidates — what a CLIP re-ranker could pick (an upper bound, not a promise)
  rerank_gain  best_of_k - first
for the keyword query ("baseline") and the LLM-planned query ("planned"). Similarity is NOT human relevance: the human
ratings (rating_sheet.py) decide whether re-ranking by CLIP really helps; `sims` is saved so they can be correlated.

    python footage_score.py --freeze /path/to/freeze --out result.json [--models b32,l14]
"""
import argparse
import json
import pathlib
import platform
import random
import statistics
import time

MODELS = {"b32": "openai/clip-vit-base-patch32", "l14": "openai/clip-vit-large-patch14"}


def bootstrap_ci(diffs: list[float], n: int = 2000) -> list[float] | None:
    if len(diffs) < 6:
        return None
    rnd = random.Random(0)
    means = sorted(statistics.fmean(rnd.choices(diffs, k=len(diffs))) for _ in range(n))
    return [round(means[int(0.025 * n)], 4), round(means[int(0.975 * n)], 4)]


def summarise(scenes: list[dict], sims: dict[str, dict[str, float]]) -> dict:
    """scenes: manifest scenes; sims: scene id -> {video id -> similarity}. Candidates keep Pexels' order."""
    per = {"baseline": [], "planned": []}
    for sc in scenes:
        for tag in per:
            vals = [sims[sc["id"]][str(v)] for v in sc[tag] if str(v) in sims.get(sc["id"], {})]
            if vals:
                per[tag].append({"first": vals[0], "best": max(vals), "mean3": statistics.fmean(vals[:3]), "mean": statistics.fmean(vals)})
    out: dict = {}
    for tag, rows in per.items():
        if rows:
            out[tag] = {"scenes": len(rows), **{f"mean_{k}": round(statistics.fmean(r[k] for r in rows), 4) for k in ("first", "best", "mean3", "mean")},
                        "mean_rerank_gain": round(statistics.fmean(r["best"] - r["first"] for r in rows), 4)}
            out[tag]["rerank_gain_95ci"] = bootstrap_ci([r["best"] - r["first"] for r in rows])
    pairs = [(a["first"], b["first"]) for a, b in zip(per["baseline"], per["planned"])] if len(per["baseline"]) == len(per["planned"]) else []
    d = [b - a for a, b in pairs]
    out["planned_minus_baseline_first"] = {"n": len(d), "mean": round(statistics.fmean(d), 4) if d else None, "ci95": bootstrap_ci(d)}
    return out


class Clip:
    def __init__(self, model_id: str) -> None:
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        t0 = time.time()
        self.model = CLIPModel.from_pretrained(model_id).to(self.device).eval()
        self.proc = CLIPProcessor.from_pretrained(model_id)
        self.load_s = round(time.time() - t0, 2)
        self.images = 0
        self.image_s = 0.0

    def _norm(self, e):
        return self.torch.nn.functional.normalize(e, dim=-1)

    def text(self, texts: list[str]):
        with self.torch.no_grad():
            x = self.proc(text=texts, return_tensors="pt", padding=True, truncation=True).to(self.device)
            e = self.model.text_projection(self.model.text_model(input_ids=x["input_ids"], attention_mask=x["attention_mask"]).pooler_output)
        return self._norm(e)

    def pictures(self, images):
        t0 = time.time()
        with self.torch.no_grad():
            x = self.proc(images=images, return_tensors="pt").to(self.device)
            e = self.model.visual_projection(self.model.vision_model(pixel_values=x["pixel_values"]).pooler_output)
        if self.device == "cuda":
            self.torch.cuda.synchronize()
        self.image_s += time.time() - t0
        self.images += len(images)
        return self._norm(e)


def main() -> None:
    from PIL import Image

    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", default="b32")
    ap.add_argument("--device", default=None, help="force 'cpu' to time the CPU on a GPU machine")
    args = ap.parse_args()
    root = pathlib.Path(args.freeze)
    man = json.loads((root / "manifest.json").read_text())
    scenes = man["scenes"]
    ids = sorted({str(v) for sc in scenes for k in ("baseline", "planned") for v in sc[k]})
    results = {}
    for key in args.models.split(","):
        import os
        if args.device == "cpu":
            os.environ["CUDA_VISIBLE_DEVICES"] = ""
        clip = Clip(MODELS[key])
        emb = {}
        for i in range(0, len(ids), 32):
            batch = ids[i:i + 32]
            imgs = [Image.open(root / "images" / f"{v}.jpg").convert("RGB") for v in batch]
            for v, e in zip(batch, clip.pictures(imgs)):
                emb[v] = e
        tx = clip.text([sc["text"] for sc in scenes])
        sims = {sc["id"]: {v: round(float(tx[j] @ emb[v]), 4) for tag in ("baseline", "planned") for v in map(str, sc[tag])} for j, sc in enumerate(scenes)}
        # floor: each sentence against a picture picked for a different scene
        rnd = random.Random(1)
        floor = [float(tx[j] @ emb[str(rnd.choice([v for o in scenes if o is not sc for v in o["planned"]] or ids))]) for j, sc in enumerate(scenes)]
        results[key] = {
            "model": MODELS[key], "summary": summarise(scenes, sims), "random_pair_floor": round(statistics.fmean(floor), 4),
            "runtime": {"device": clip.device, "gpu": clip.torch.cuda.get_device_name(0) if clip.device == "cuda" else None,
                        "torch": clip.torch.__version__, "transformers": __import__("transformers").__version__, "python": platform.python_version(),
                        "model_load_s": clip.load_s, "pictures": clip.images, "picture_embed_s": round(clip.image_s, 2),
                        "pictures_per_s": round(clip.images / clip.image_s, 1) if clip.image_s else None},
            "sims": sims,
        }
        print(json.dumps({k: results[key][k] for k in ("model", "summary", "random_pair_floor", "runtime")}, indent=1), flush=True)
    pathlib.Path(args.out).write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "freeze": {k: man[k] for k in ("date", "k", "plan_version", "complete")},
                                                  "scenes": len(scenes), "models": results}, indent=1))
    print("saved", args.out)


if __name__ == "__main__":
    main()
