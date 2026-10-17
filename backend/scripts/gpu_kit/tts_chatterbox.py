"""Chatterbox (MIT, reported; has an emotion 'exaggeration' control) speaks the 3 test scripts at two intensities. Run inside the chatterbox venv.
    python tts_chatterbox.py INPUTS.json OUT_DIR
"""
import json
import pathlib
import sys
import time

import torch
import torchaudio as ta
from chatterbox.tts import ChatterboxTTS

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log_timing, pack  # noqa: E402

cfg = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
import perth  # noqa: E402

if perth.PerthImplicitWatermarker is None:
    # resemble-perth sets this to None when `pkg_resources` cannot be imported (setuptools 81+ removed it). The fix is `setuptools<81` in the venv.
    sys.exit("perth watermarker missing: install 'setuptools<81' into this venv (see the notebook cell) and run again")
model = ChatterboxTTS.from_pretrained(device="cuda")
gap = torch.zeros(int(0.22 * model.sr))
for s in cfg["scripts"]:
    for exaggeration in (0.5, 0.85):
        torch.manual_seed(7)
        t0 = time.time()
        parts = []
        for piece in pack(s["text"], 240):
            wav = model.generate(piece, exaggeration=exaggeration, cfg_weight=0.4)
            parts += [wav.squeeze(0).cpu(), gap]
        full = torch.cat(parts).unsqueeze(0)
        ta.save(str(out / f"{s['id']}__chatterbox_x{exaggeration}.wav"), full, model.sr)
        dur, took = full.shape[1] / model.sr, time.time() - t0
        log_timing(out / "timing_gpu.json", script=s["id"], model=f"chatterbox_x{exaggeration}", device="gpu", audio_s=round(dur, 2), took_s=round(took, 2), realtime_factor=round(dur / took, 2))
        print(s["id"], exaggeration, f"{dur:.1f}s audio in {took:.1f}s", flush=True)
