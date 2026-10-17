"""Text-to-video with Wan2.1-T2V-1.3B (Apache-2.0, reported) for 3 test scenes; measures seconds per clip. Run inside the diffusers venv.
    python video_wan.py scenes.json OUT_DIR
Honest purpose: put a measured cost on AI-generated scenes (free T4 GPU) and let a person judge the result. Not a production path.
"""
import json
import pathlib
import sys
import time

import torch
from diffusers import AutoencoderKLWan, WanPipeline
from diffusers.utils import export_to_video

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log_timing  # noqa: E402

cfg = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
model_id = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"
vae = AutoencoderKLWan.from_pretrained(model_id, subfolder="vae", torch_dtype=torch.float32)
dtype = torch.bfloat16
try:
    pipe = WanPipeline.from_pretrained(model_id, vae=vae, torch_dtype=dtype)
except Exception as e:  # noqa: BLE001
    print("bf16 load failed, trying fp16:", e, flush=True)
    dtype = torch.float16
    pipe = WanPipeline.from_pretrained(model_id, vae=vae, torch_dtype=dtype)
pipe.enable_model_cpu_offload()          # a 15 GB T4 cannot hold the text encoder and the video model together
NEG = "blurry, distorted, deformed, low quality, watermark, text, subtitles, static"
for sc in cfg["scenes"]:
    t0 = time.time()
    g = torch.Generator("cpu").manual_seed(11)
    frames = pipe(prompt=sc["prompt"], negative_prompt=NEG, height=cfg.get("height", 832), width=cfg.get("width", 480),
                  num_frames=cfg.get("frames", 33), guidance_scale=5.0, num_inference_steps=cfg.get("steps", 20), generator=g).frames[0]
    path = out / f"{sc['id']}__wan1.3b.mp4"
    export_to_video(frames, str(path), fps=16)
    took = time.time() - t0
    log_timing(out / "timing_gpu.json", scene=sc["id"], model="wan2.1-t2v-1.3b", dtype=str(dtype), frames=cfg.get("frames", 33),
               seconds_of_video=round(cfg.get("frames", 33) / 16, 2), took_s=round(took, 1), peak_gpu_gb=round(torch.cuda.max_memory_allocated() / 1e9, 1))
    print(sc["id"], f"{took:.0f}s for {cfg.get('frames', 33) / 16:.1f}s of video", flush=True)
