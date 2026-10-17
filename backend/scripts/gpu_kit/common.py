"""Small helpers shared by the GPU experiments (no heavy imports, so they are unit-testable on a laptop)."""
import json
import pathlib
import re
import subprocess
import time


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", " ".join(text.split())) if s.strip()]


def pack(text: str, limit: int = 240) -> list[str]:
    """Sentences packed into pieces of at most `limit` characters (a sentence is never split)."""
    out: list[str] = []
    cur = ""
    for s in sentences(text):
        if cur and len(cur) + 1 + len(s) > limit:
            out.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        out.append(cur)
    return out


def to_mp3(src: str, dst: str) -> None:
    """Every clip is normalised to the same loudness so a listener is not swayed by volume."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "24000", "-b:a", "128k", dst], check=True)


def log_timing(path: pathlib.Path, **row) -> None:
    rows = json.loads(path.read_text()) if path.exists() else []
    rows.append({**row, "t": time.strftime("%H:%M:%S")})
    path.write_text(json.dumps(rows, indent=1))
