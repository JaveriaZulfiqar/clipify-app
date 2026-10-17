"""Cross-fade between scenes (optional; the default is still hard cuts, which cost nothing).

Each scene except the last is rendered `fade` seconds LONGER than its slot, and ffmpeg's `xfade` blends that extra tail into the start of
the next scene. The overlap is paid for by the extra tail, so the joined video has exactly the same total length as with hard cuts and every cut
still lands on its word boundary: the voiceover stays in sync. Cost: the joined video must be re-encoded once (the hard-cut join is a stream copy),
roughly 20-30 s on the 2-vCPU server for a 30 s video (to be measured on the server).
"""
import shutil
import subprocess

FADE_SECONDS = 0.2


def crossfade_join(paths: list, durations: list[float], fade: float, out_path: str, ffmpeg: str = "ffmpeg") -> None:
    """`durations[i]` is scene i's slot length WITHOUT the extra tail; `paths[i]` is its file (slot + `fade`, except the last, which is the slot)."""
    n = len(paths)
    if n == 0:
        raise ValueError("nothing to join")
    if n == 1:
        shutil.copy(str(paths[0]), out_path)
        return
    cmd = [ffmpeg, "-y"]
    for p in paths:
        cmd += ["-i", str(p)]
    parts, prev, offset = [], "0:v", 0.0
    for k in range(1, n):
        offset += durations[k - 1]
        parts.append(f"[{prev}][{k}:v]xfade=transition=fade:duration={fade}:offset={offset:.3f}[v{k}]")
        prev = f"v{k}"
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{prev}]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "24", str(out_path)]
    subprocess.run(cmd, check=True, capture_output=True)
