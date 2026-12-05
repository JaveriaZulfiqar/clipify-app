"""Downloads the open ONNX models the Magic Editor needs into backend/models (/app/models in the container).

    docker compose exec -T -w /app -e PYTHONPATH=/app app python scripts/get_magic_models.py

Each file is checked against the SHA-256 Hugging Face publishes for it, so a corrupted or swapped download is rejected.

  lama_fp32.onnx                    Carve/LaMa-ONNX   Apache-2.0   ~208 MB   fills in painted-over areas (inpainting)
  mobile_sam_image_encoder.onnx     Acly/MobileSAM    MIT          ~28 MB    reads the picture once for click-to-select
  sam_mask_decoder_single.onnx      Acly/MobileSAM    MIT          ~16 MB    turns the clicks into one mask
"""
import hashlib
import json
import os
import urllib.request
from pathlib import Path

FILES = [
    ("Carve/LaMa-ONNX", "lama_fp32.onnx"),
    ("Acly/MobileSAM", "mobile_sam_image_encoder.onnx"),
    ("Acly/MobileSAM", "sam_mask_decoder_single.onnx"),
]
DEST = Path(os.getenv("MAGIC_MODELS_DIR", str(Path(__file__).resolve().parent.parent / "models")))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    for repo, name in FILES:
        meta = {f["path"]: f for f in json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/tree/main"))}
        want = meta[name]["lfs"]["oid"]
        target = DEST / name
        if target.exists() and sha256(target) == want:
            print("already ok", name)
            continue
        part = target.with_suffix(".part")
        urllib.request.urlretrieve(f"https://huggingface.co/{repo}/resolve/main/{name}", part)
        if sha256(part) != want:
            part.unlink()
            raise SystemExit(f"CHECKSUM MISMATCH for {name}; not installed")
        part.rename(target)
        print("downloaded and verified", name, round(target.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
