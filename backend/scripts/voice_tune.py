"""Measure how much between-phrase variation each delivery intensity produces (a tuning aid, not a quality test).

    python voice_tune.py --out DIR            # internet + ffmpeg; writes DIR/tune.json and prints a table
Intensity 0 = every sentence at the same settings (control: sentence-by-sentence with no variation), 1 = the first version, 2-3 = stronger.
"""
import argparse
import asyncio
import json
import pathlib
import shutil
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import voice_ab as v  # noqa: E402
from app.services import consistency, delivery  # noqa: E402


async def main(out: pathlib.Path):
    out.mkdir(parents=True, exist_ok=True)
    rows = json.loads(v.DATA.read_text())
    picks = [r for r in rows if r["kind"] == "explainer"][:1] + [r for r in rows if r["kind"] == "poem"] + [r for r in rows if r["kind"] == "story"]
    result = {}
    for si, r in enumerate(picks):
        text = consistency.speakable(r["script"])
        result[r["topic"]] = {}
        await v.make_old(text, str(out / f"{si}_old.mp3"), out)
        result[r["topic"]]["old"] = v.measure(str(out / f"{si}_old.mp3"))
        for inten in (0, 1, 2, 3):
            segs = delivery.plan(text, "casual", intensity=inten)
            paths = [str(out / f"{si}_{inten}_{i:02d}.mp3") for i in range(len(segs))]
            gate = asyncio.Semaphore(3)

            async def one(i, sg):
                rt, p, vol = sg.prosody()
                async with gate:
                    await v.speak(sg.text, v.MODERN, rt, p, vol, paths[i])
            await asyncio.gather(*(one(i, s) for i, s in enumerate(segs)))
            raw = str(out / f"{si}_{inten}.mp3")
            delivery.join(paths, [s.pause_after for s in segs], raw, v.FFMPEG)
            result[r["topic"]][f"x{inten}"] = v.measure(raw)
        print(r["topic"], json.dumps(result[r["topic"]]), flush=True)
    keys = ["old", "x0", "x1", "x2", "x3"]
    print("\nmean over scripts:", flush=True)
    for k in keys:
        for m in ("between_phrase_pitch_sd_semitones", "between_phrase_loudness_sd_db", "total_pause_s", "seconds"):
            vals = [result[t][k].get(m) for t in result if result[t][k].get(m) is not None]
            print(f"  {k:4} {m:36} {statistics.fmean(vals):.2f}" if vals else f"  {k:4} {m} n/a")
    (out / "tune.json").write_text(json.dumps(result, indent=1))
    for f in out.glob("*.mp3"):
        f.unlink()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True)
    asyncio.run(main(pathlib.Path(ap.parse_args().out)))
