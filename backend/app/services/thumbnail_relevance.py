"""How well a thumbnail picture matches what the video is about, with CLIP (a model that scores picture-text similarity).

The small public model `openai/clip-vit-base-patch32` runs on the server's CPU. It is loaded on first use (a ~600 MB download into
the Hugging Face cache volume, so the first call is slow) and every failure returns None: the ranking then uses the technical score
alone and the page says so. The number is "this picture and this description go together", on a 0-100 scale made from the raw
cosine similarity. It is a measurement of match, not a prediction of clicks.
"""
import io
import logging
import os
import threading

log = logging.getLogger("uvicorn.error")

MODEL_ID = os.getenv("CLIP_MODEL", "openai/clip-vit-base-patch32")
COS_LOW, COS_HIGH = 0.16, 0.34     # raw similarities that map to 0 and 100: typical for unrelated vs clearly matching pairs
_lock = threading.Lock()
_state: dict = {}


def to_percent(cosine: float) -> float:
    return round(max(0.0, min(100.0, (cosine - COS_LOW) / (COS_HIGH - COS_LOW) * 100.0)), 1)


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
        inputs = proc(text=[description[:300]], images=pics, return_tensors="pt", padding=True, truncation=True)
        with torch.no_grad():
            out = model(**inputs)
        img = out.image_embeds if hasattr(out, "image_embeds") else None
        txt = out.text_embeds if hasattr(out, "text_embeds") else None
        if img is None or txt is None:
            return None
        img = img / img.norm(dim=-1, keepdim=True)
        txt = txt / txt.norm(dim=-1, keepdim=True)
        return [to_percent(float(c)) for c in (img @ txt.T).squeeze(-1)]
    except Exception as e:  # noqa: BLE001
        log.warning("CLIP scoring failed: %s", str(e)[:160])
        return None
