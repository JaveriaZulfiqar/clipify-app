"""Text-to-video with Wan2.1-T2V-1.3B (Apache-2.0, reported) for 3 test scenes; measures seconds per clip. Run inside the diffusers venv.
    python video_wan.py scenes.json OUT_DIR
Honest purpose: put a measured cost on AI-generated scenes (free T4 GPU) and let a person judge the result. Not a production path.
"""
import json
import pathlib
import sys
import time

import numpy as np
import torch
from diffusers import AutoencoderKLWan, WanPipeline
from diffusers.utils import export_to_video

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log_timing  # noqa: E402

cfg = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
model_id = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"
vae = AutoencoderKLWan.from_pretrained(model_id, subfolder="vae", torch_dtype=torch.float32)
# The text encoder (UMT5) overflows in fp16, so it stays bf16; the video transformer runs in fp16 because a T4 (sm75) has no fused bf16
# attention: with bf16 the first run tried to allocate a 9 GB attention matrix and ran out of memory.
pipe = WanPipeline.from_pretrained(model_id, vae=vae, torch_dtype=torch.bfloat16)
pipe.transformer.to(torch.float16)
dtype = "transformer fp16 / text encoder bf16"
if hasattr(pipe.vae, "enable_tiling"):          # diffusers 0.33.1's Wan VAE has no tiling switch (first Kaggle run crashed here)
    pipe.vae.enable_tiling()
pipe.enable_model_cpu_offload()          # a 15 GB T4 cannot hold the text encoder and the video model together
NEG = "blurry, distorted, deformed, low quality, watermark, text, subtitles, static"
SIZES = [(cfg.get("height", 832), cfg.get("width", 480)), (576, 320)]   # second entry is the fallback if the first runs out of GPU memory


def render(prompt: str):
    for h, w in SIZES:
        try:
            g = torch.Generator("cpu").manual_seed(11)
            frames = pipe(prompt=prompt, negative_prompt=NEG, height=h, width=w, num_frames=cfg.get("frames", 33), guidance_scale=5.0,
                          num_inference_steps=cfg.get("steps", 20), generator=g).frames[0]
            return frames, h, w
        except torch.OutOfMemoryError:
            print(f"out of memory at {h}x{w}, trying a smaller size", flush=True)
            torch.cuda.empty_cache()
    raise SystemExit("out of memory at every size tried")


for sc in cfg["scenes"]:
    t0 = time.time()
    frames, h, w = render(sc["prompt"])
    path = out / f"{sc['id']}__wan1.3b.mp4"
    export_to_video(frames, str(path), fps=16)
    took = time.time() - t0
    brightness = float(np.asarray(frames[0]).mean())
    if brightness < 3:
        print("WARNING: the first frame is almost black (possible fp16 overflow); judge this clip accordingly", flush=True)
    log_timing(out / "timing_gpu.json", scene=sc["id"], model="wan2.1-t2v-1.3b", dtype=dtype, size=f"{w}x{h}", frames=cfg.get("frames", 33),
               seconds_of_video=round(cfg.get("frames", 33) / 16, 2), took_s=round(took, 1), first_frame_brightness=round(brightness, 1),
               peak_gpu_gb=round(torch.cuda.max_memory_allocated() / 1e9, 1))
    print(sc["id"], f"{w}x{h}, {took:.0f}s for {cfg.get('frames', 33) / 16:.1f}s of video", flush=True)
