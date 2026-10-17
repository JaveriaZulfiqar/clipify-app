"""Optional footage re-ranking with CLIP (off by default: set FOOTAGE_RERANK=clip to enable).

Pexels returns clips in its own relevance order and the pipeline used to take the first usable one. This module
re-orders the candidates by how well each clip's preview picture matches the scene's sentence, using the pretrained
`openai/clip-vit-base-patch32`. Evidence (docs/BENCHMARK_GUIDE.md): on 40 scenes rated blind by one person, the picture CLIP
chose scored 1.05 on a 0-2 scale against 0.60 for the first result of the planned query and 0.73 for the first keyword
result (paired difference +0.45, 95 % CI +0.15 to +0.75). One rater, 40 scenes, mostly explainer videos; on the 15 poem
and story scenes the re-ranker did not help, so this stays opt-in until more raters confirm.

Cost: about 12 pictures/s on the 2-vCPU server (measured), so ~1.5-2 s per scene once the model is loaded; the model
(~600 MB RAM) loads on first use and stays in the worker process. It needs torch + transformers, which the default
image does not contain (requirements-rerank.txt). Every failure (missing library, slow or failed picture download, any
error) returns the candidates in their original order, so enabling it can never break a render.
"""
import io
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

log = logging.getLogger("uvicorn.error")

MODEL_ID = "openai/clip-vit-base-patch32"
MAX_CANDIDATES = 20
BUDGET_SECONDS = 25          # give up and keep Pexels' order if scoring takes longer than this

_model = None
_unavailable = False


def enabled() -> bool:
    return os.getenv("FOOTAGE_RERANK", "off").strip().lower() == "clip" and not _unavailable


def order_by_scores(candidates: list[dict], scores: dict[str, float]) -> list[dict]:
    """Highest score first; candidates without a score keep their original relative order after the scored ones."""
    scored = [c for c in candidates if c["id"] in scores]
    rest = [c for c in candidates if c["id"] not in scores]
    return sorted(scored, key=lambda c: -scores[c["id"]]) + rest


def _load():
    global _model
    if _model is None:
        import torch
        from transformers import CLIPModel, CLIPProcessor

        _model = (CLIPModel.from_pretrained(MODEL_ID).eval(), CLIPProcessor.from_pretrained(MODEL_ID), torch)
    return _model


def _fetch(url: str):
    from PIL import Image

    r = httpx.get(url, timeout=6, follow_redirects=True)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGB")


def _scores(text: str, candidates: list[dict]) -> dict[str, float]:
    model, proc, torch = _load()
    with ThreadPoolExecutor(max_workers=8) as pool:
        pics = list(pool.map(lambda c: _safe_fetch(c.get("image")), candidates))
    ok = [(c, p) for c, p in zip(candidates, pics) if p is not None]
    if not ok:
        return {}
    with torch.no_grad():
        t = proc(text=[text], return_tensors="pt", padding=True, truncation=True)
        te = model.text_projection(model.text_model(input_ids=t["input_ids"], attention_mask=t["attention_mask"]).pooler_output)
        im = proc(images=[p for _, p in ok], return_tensors="pt")
        ie = model.visual_projection(model.vision_model(pixel_values=im["pixel_values"]).pooler_output)
    te, ie = (torch.nn.functional.normalize(x, dim=-1) for x in (te, ie))
    sims = (ie @ te[0]).tolist()
    return {c["id"]: s for (c, _), s in zip(ok, sims)}


def _safe_fetch(url):
    if not url:
        return None
    try:
        return _fetch(url)
    except Exception:  # noqa: BLE001
        return None


def rerank(text: str, candidates: list[dict]) -> list[dict]:
    """Candidates re-ordered by CLIP similarity to `text`; the original order on any problem."""
    global _unavailable
    if not enabled() or len(candidates) < 2 or not text.strip():
        return candidates
    pool = candidates[:MAX_CANDIDATES]
    t0 = time.time()
    try:
        scores = _scores(text, pool)
    except ImportError as e:
        _unavailable = True
        log.warning("FOOTAGE_RERANK=clip but torch/transformers are not installed (%s); re-ranking disabled", e)
        return candidates
    except Exception as e:  # noqa: BLE001
        log.warning("clip re-rank failed, keeping Pexels order: %s", e)
        return candidates
    if time.time() - t0 > BUDGET_SECONDS:
        log.warning("clip re-rank took %.0f s", time.time() - t0)
    return order_by_scores(pool, scores) + candidates[MAX_CANDIDATES:]
