"""Second blind listening test: change ONE thing at a time, all as a single request (no sentence splicing).

    python voice_ab2.py --out DIR [--scripts 3]
Variants (all one Edge-TTS request over the whole script):
  andrew_orig     en-US-AndrewNeural, original processing (the version that scored 3.3/5 in the first test) = control
  andrew_modern   en-US-AndrewMultilingualNeural, same processing (isolates the voice)
  jenny_orig      en-US-JennyNeural (the app's default casual female voice), original processing
  ava_modern      en-US-AvaMultilingualNeural (female, tagged "Expressive"), same processing
  andrew_pauses   en-US-AndrewNeural, long silences shortened to 0.3 s instead of deleted (isolates the pause handling)
"""
import argparse
import asyncio
import json
import pathlib
import random
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import voice_ab as v  # noqa: E402
from app.services import consistency  # noqa: E402

VARIANTS = {
    "andrew_orig": ("en-US-AndrewNeural", False), "andrew_modern": ("en-US-AndrewMultilingualNeural", False),
    "jenny_orig": ("en-US-JennyNeural", False), "ava_modern": ("en-US-AvaMultilingualNeural", False),
    "andrew_pauses": ("en-US-AndrewNeural", True),
}


async def make(text, voice, keep_pause, path, work, tag):
    raw, norm = str(work / f"{tag}_raw.mp3"), str(work / f"{tag}_norm.mp3")
    await v.speak(text, voice, "+0%", "+0Hz", "+0%", raw)
    subprocess.run([v.FFMPEG, "-y", "-i", raw, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", norm], check=True, capture_output=True)
    sil = "silenceremove=stop_periods=-1:stop_duration=0.5:" + ("stop_silence=0.3:" if keep_pause else "") + "stop_threshold=-40dB"
    subprocess.run([v.FFMPEG, "-y", "-i", norm, "-af", sil, path], check=True, capture_output=True)


async def main(out, n):
    (out / "audio").mkdir(parents=True, exist_ok=True)
    work = out / "work"; work.mkdir(exist_ok=True)
    rows = json.loads(v.DATA.read_text())
    picks = ([r for r in rows if r["kind"] == "explainer"][:1] + [r for r in rows if r["kind"] == "poem"] + [r for r in rows if r["kind"] == "story"])[:n]
    rnd = random.Random(11)
    page, key, meas = [], {}, {}
    for si, r in enumerate(picks):
        text = consistency.speakable(r["script"]); sid = f"s{si}"
        names = list(VARIANTS); rnd.shuffle(names)
        labels = "ABCDE"[:len(names)]
        key[sid] = dict(zip(labels, names)); meas[sid] = {}
        for lab, name in zip(labels, names):
            voice, keep = VARIANTS[name]
            dest = out / "audio" / f"{sid}_{lab}.mp3"
            await make(text, voice, keep, str(dest), work, f"{sid}{lab}")
            meas[sid][name] = v.measure(str(dest))
        page.append({"id": sid, "text": r["topic"] + ": " + text[:110] + "…", "items": [{"label": l, "file": f"{sid}_{l}.mp3"} for l in labels]})
        print(sid, r["topic"], "done", flush=True)
    (out / "listen.html").write_text(v.PAGE.replace("__DATA__", json.dumps(page)))
    (out / "key.json").write_text(json.dumps(key)); (out / "measurements.json").write_text(json.dumps(meas, indent=1))
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--scripts", type=int, default=3)
    a = ap.parse_args(); asyncio.run(main(pathlib.Path(a.out), a.scripts))
