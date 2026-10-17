"""Thumbnail backgrounds with Stable Diffusion XL base (CreativeML OpenRAIL++-M, reported to allow commercial use): the prompt style used
today ('baseline') against the category-aware prompt ('category'), same seed, same headline overlay. Scores each image automatically
(validator, CLIP topic similarity, face size) and writes images for a blind human rating. Run inside the diffusers venv.
    python thumb_sdxl.py topics.json OUT_DIR
"""
import json
import pathlib
import sys
import time

import cv2
import numpy as np
import torch
from diffusers import StableDiffusionXLPipeline
from PIL import Image, ImageDraw, ImageFont
from transformers import CLIPModel, CLIPProcessor

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log_timing  # noqa: E402
import thumbnail_checks as tc  # noqa: E402  (copied from backend/app/services; only needs numpy, Pillow, OpenCV)

LOOK = {  # same table as thumbnail_styles.CATEGORY_LOOK
    "educational": "clean bright studio look, very high contrast, one clear subject, uncluttered",
    "gaming": "neon purple and cyan glow, dynamic low angle, energetic atmosphere",
    "entertainment": "vivid saturated colors, playful mood, strong rim light, big exaggerated expression",
    "commentary": "plain dark background, tight face close-up, strong side light, serious mood",
    "storytelling": "cinematic moody lighting, teal and orange grade, shallow depth of field, mysterious atmosphere",
    "business": "clean modern office or city skyline, confident pose, cool blue tones",
    "lifestyle": "warm natural light, soft friendly colors, bright cheerful mood",
}
FACE = {"shocked": "wide eyes and an open-mouthed shocked expression", "excited": "a huge excited open-mouth grin", "smiling": "a big confident smile",
        "serious": "an intense serious stare", "curious": "a curious raised-eyebrow look"}
TAIL = ", photorealistic, sharp focus, vivid saturated colors, professional YouTube thumbnail photo, no text, no letters"
NEG = "text, letters, watermark, logo, blurry, deformed, extra fingers, low quality"


def prompt(plan: dict, arm: str) -> str:
    look = f", {LOOK[plan['category']]}" if arm == "category" else ""
    return (f"close-up portrait of {plan['person']}, head and shoulders fully in frame, with {FACE[plan['emotion']]}, looking straight into the camera, "
            f"face large and slightly right of center, {plan['scene']} in the background{look}{TAIL}")


def headline(img: Image.Image, text: str) -> Image.Image:
    img = img.convert("RGB").resize((1280, 720), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 96)
    except OSError:
        font = ImageFont.load_default(size=96)
    words, lines, cur = text.upper().split(), [], ""
    for w in words:
        if cur and d.textlength(cur + " " + w, font=font) > 640:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    y = 720 - 40 - 110 * len(lines)
    for ln in lines:
        d.text((40, y), ln, font=font, fill="white", stroke_width=8, stroke_fill="black")
        y += 110
    return img


cfg = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2]); (out / "images").mkdir(parents=True, exist_ok=True)
pipe = StableDiffusionXLPipeline.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0", torch_dtype=torch.float16, variant="fp16", use_safetensors=True).to("cuda")
clip = CLIPModel.from_pretrained("openai/clip-vit-base-patch32").to("cuda").eval()
proc = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
try:
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
except AttributeError:
    print("OpenCV has no CascadeClassifier here (", getattr(cv2, "__file__", "?"), getattr(cv2, "__version__", "?"), ") - face size will be reported as n/a", flush=True)
    cascade = None
rows = []
for t in cfg["topics"]:
    for arm in ("baseline", "category"):
        t0 = time.time()
        img = pipe(prompt(t, arm), negative_prompt=NEG, width=1024, height=576, num_inference_steps=28, guidance_scale=6.5,
                   generator=torch.Generator("cuda").manual_seed(t["seed"])).images[0]
        final = headline(img, t["headline"])
        name = f"{t['id']}__{arm}.png"
        final.save(out / "images" / name)
        data = (out / "images" / name).read_bytes()
        v = tc.check_thumbnail(data)
        with torch.no_grad():
            x = proc(text=[t["topic"]], images=[final], return_tensors="pt", padding=True).to("cuda")
            te = clip.text_projection(clip.text_model(input_ids=x["input_ids"], attention_mask=x["attention_mask"]).pooler_output)
            ie = clip.visual_projection(clip.vision_model(pixel_values=x["pixel_values"]).pooler_output)
            sim = float(torch.nn.functional.cosine_similarity(te, ie).item())
        gray = np.array(img.convert("L"))
        faces = cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60)) if cascade is not None else []
        face_ratio = float(max((f[2] for f in faces), default=0)) / gray.shape[1] if cascade is not None else None
        rows.append({"topic": t["id"], "arm": arm, "validator_passed": v.passed, "problems": [p.id for p in v.problems], "clip_topic_similarity": round(sim, 4),
                     "face_width_ratio": None if face_ratio is None else round(face_ratio, 3), "faces": len(faces), "contrast": v.metrics.get("contrast"), "sharpness": v.metrics.get("sharpness"),
                     "seconds": round(time.time() - t0, 1)})
        print(t["id"], arm, rows[-1], flush=True)
(out / "results.json").write_text(json.dumps(rows, indent=1))
log_timing(out / "timing_gpu.json", model="sdxl-base-1.0", images=len(rows), mean_s=round(sum(r["seconds"] for r in rows) / len(rows), 1))
