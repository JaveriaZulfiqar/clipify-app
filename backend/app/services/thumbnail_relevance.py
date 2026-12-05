"""How well a thumbnail picture matches what the video is about, with CLIP (a model that scores picture-text similarity).

The small public model `openai/clip-vit-base-patch32` runs on the server's CPU. It is loaded on first use (a ~600 MB download into
the Hugging Face cache volume, so the first call is slow) and every failure returns None: the ranking then uses the technical score
alone and the page says so. The number is the share (0-100) CLIP gives to "this picture shows this description" when it is weighed
against generic alternatives. It is a measurement of match, not a prediction of clicks.
"""
import io
import logging
import os
import threading

log = logging.getLogger("uvicorn.error")

MODEL_ID = os.getenv("CLIP_MODEL", "openai/clip-vit-base-patch32")
# Raw cosine similarities are not comparable between sentences (a long description scores lower than a short one even when it fits
# better), so the description is weighed against generic alternatives and the number is the share CLIP gives to the description.
ALTERNATIVES = ["a blurry, dark or empty picture", "a generic stock photo unrelated to any topic", "plain text on a flat background"]
LOGIT_SCALE = 100.0                # CLIP's own temperature
_lock = threading.Lock()
_state: dict = {}


def to_percent(cosines: list[float]) -> float:
    """Share (0-100) that CLIP gives the description (first value) against the alternatives (the rest)."""
    import math
    logits = [LOGIT_SCALE * c for c in cosines]
    top = max(logits)
    exps = [math.exp(l - top) for l in logits]
    return round(100.0 * exps[0] / sum(exps), 1)


def combine(technical: float, relevance: float | None, weight: float = 0.5) -> float:
    """Final rank score. Without a relevance number the technical score stands alone; a technically critical picture (0) stays 0."""
    if technical <= 0 or relevance is None:
        return technical
    return round((1 - weight) * technical + weight * relevance, 1)


def _load():
    with _lock:
        if "model" in _state:
            return _state["model"], _state["proc"]
        if _state.get("failed"):
            return None, None
        try:
            import torch  # noqa: F401
            from transformers import CLIPModel, CLIPProcessor
            _state["model"] = CLIPModel.from_pretrained(MODEL_ID).eval()
            _state["proc"] = CLIPProcessor.from_pretrained(MODEL_ID)
            return _state["model"], _state["proc"]
        except Exception as e:  # noqa: BLE001
            log.warning("CLIP not available, thumbnails are ranked on technical quality only: %s", str(e)[:160])
            _state["failed"] = True
            return None, None


def relevance(images: list[bytes], description: str) -> list[float] | None:
    """0-100 for each image against `description`, or None when the model cannot run."""
    description = (description or "").strip()
    if not images or not description:
        return None
    model, proc = _load()
    if model is None:
        return None
    try:
        import torch
        from PIL import Image
        pics = [Image.open(io.BytesIO(b)).convert("RGB") for b in images]
        inputs = proc(text=[description[:300]] + ALTERNATIVES, images=pics, return_tensors="pt", padding=True, truncation=True)
        with torch.no_grad():
            out = model(**inputs)
        img = out.image_embeds if hasattr(out, "image_embeds") else None
        txt = out.text_embeds if hasattr(out, "text_embeds") else None
        if img is None or txt is None:
            return None
        img = img / img.norm(dim=-1, keepdim=True)
        txt = txt / txt.norm(dim=-1, keepdim=True)
        sims = img @ txt.T                                  # images x texts
        return [to_percent([float(x) for x in row]) for row in sims]
    except Exception as e:  # noqa: BLE001
        log.warning("CLIP scoring failed: %s", str(e)[:160])
        return None


# Things an image model draws instead of what was asked (a machine-gun request once came back as a tank). A picture "fits" when
# CLIP finds the requested thing more likely than every one of these. Ones that share a word with the request are left out.
CONFUSERS = [
    "a tank or armoured military vehicle", "a car or truck", "an airplane or helicopter", "a ship or boat", "a person",
    "a crowd of people", "a building or city street", "an empty landscape with no clear object", "an animal",
    "a cartoon or illustration", "food on a plate", "a battlefield with smoke and explosions",
]


def shows(image: bytes, main: str) -> dict | None:
    """Does the picture show `main`? {"fits", "score" (CLIP's share for main, 0-100), "best" (what CLIP thinks it shows)}, or None
    when CLIP cannot run (the picture is then used unchecked)."""
    main = " ".join((main or "").split())[:80]
    if not image or not main:
        return None
    model, proc = _load()
    if model is None:
        return None
    try:
        import torch
        from PIL import Image

        from app.services.image_prompt import key_terms
        mine = {t.rstrip("s") for t in key_terms(main)}
        others = [c for c in CONFUSERS if not ({t.rstrip("s") for t in key_terms(c)} & mine)]
        texts = [f"a photo of {main}"] + [f"a photo of {c}" for c in others]
        pic = Image.open(io.BytesIO(image)).convert("RGB")
        inputs = proc(text=texts, images=[pic], return_tensors="pt", padding=True, truncation=True)
        with torch.no_grad():
            out = model(**inputs)
        probs = out.logits_per_image.softmax(dim=-1)[0].tolist()
        best = max(range(len(texts)), key=lambda i: probs[i])
        return {"fits": best == 0, "score": round(100 * probs[0], 1), "best": texts[best][len("a photo of "):]}
    except Exception as e:  # noqa: BLE001
        log.warning("CLIP subject check failed: %s", str(e)[:160])
        return None
