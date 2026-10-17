"""Kokoro-82M (Apache-2.0, reported) speaks the 3 test scripts with 2 voices. Run inside the kokoro venv.
    python tts_kokoro.py INPUTS.json OUT_DIR            (GPU if present; set CUDA_VISIBLE_DEVICES= for a CPU timing run)
"""
import json
import pathlib
import sys
import time

import numpy as np
import soundfile as sf
import torch

SPACY_MODEL = "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"


def ensure_spacy_model() -> None:
    """misaki (Kokoro's text front end) wants en_core_web_sm; its own downloader installs into the wrong Python on Kaggle, so install it here."""
    import importlib.util
    import shutil
    import subprocess
    if importlib.util.find_spec("en_core_web_sm"):
        return
    uv = shutil.which("uv")
    cmd = [uv, "pip", "install", "--python", sys.executable, "-q", SPACY_MODEL] if uv else [sys.executable, "-m", "pip", "install", "-q", SPACY_MODEL]
    subprocess.run(cmd, check=True)
    importlib.invalidate_caches()


ensure_spacy_model()
from kokoro import KPipeline  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log_timing  # noqa: E402

cfg = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
tag = "cpu" if not torch.cuda.is_available() else "gpu"
pipe = KPipeline(lang_code="a")
for s in cfg["scripts"]:
    for voice in ("af_heart", "am_adam"):
        t0 = time.time()
        parts = []
        for _gs, _ps, audio in pipe(s["text"], voice=voice, speed=1.0, split_pattern=r"(?<=[.!?])\s+"):
            a = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio)
            parts += [a.astype(np.float32), np.zeros(int(0.22 * 24000), dtype=np.float32)]
        wav = np.concatenate(parts)
        sf.write(out / f"{s['id']}__kokoro_{voice}.wav", wav, 24000)
        dur, took = len(wav) / 24000, time.time() - t0
        log_timing(out / f"timing_{tag}.json", script=s["id"], model=f"kokoro_{voice}", device=tag, audio_s=round(dur, 2), took_s=round(took, 2), realtime_factor=round(dur / took, 2))
        print(s["id"], voice, f"{dur:.1f}s audio in {took:.1f}s ({dur / took:.1f}x real time, {tag})", flush=True)
