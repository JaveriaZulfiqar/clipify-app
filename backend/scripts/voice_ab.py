"""Blind A/B listening test for voiceover delivery, plus objective measurements of what can be measured.

    python voice_ab.py --out DIR [--scripts 3]       # needs internet (Edge-TTS) and ffmpeg; no API keys
Writes DIR/audio/*.mp3, DIR/listen.html (blind page: play, rate 1-5, download ratings), DIR/key.json (do not look before rating)
and DIR/measurements.json.

Variants per script:
  old        the original behaviour: one request, constant speed/pitch, silences over 0.5 s deleted, classic voice
  classic    expressive delivery (services/delivery.py) with the classic voice
  modern     expressive delivery with the modern multilingual voice (what the app now uses for English)
Measurements (proxies only; they do NOT say "sounds human"):
  pauses_over_200ms, total_pause_s   from ffmpeg silencedetect
  pitch_spread_semitones             standard deviation of the voiced pitch (autocorrelation estimate): flat reading is low
  seconds                            total length
The rating page is the actual evidence: one person's judgement is a start; use several listeners.
"""
import argparse
import asyncio
import json
import pathlib
import random
import re
import shutil
import statistics
import subprocess
import sys

import edge_tts

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app.services import consistency, delivery  # noqa: E402

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
CLASSIC, MODERN = "en-US-AndrewNeural", "en-US-AndrewMultilingualNeural"
DATA = HERE / "data" / "footage_eval_scripts.json"


async def speak(text, voice, rate, pitch, volume, path):
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch, volume=volume).save(path)
            return
        except Exception:  # noqa: BLE001
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError("speech failed")


async def make_old(text, path, work):
    raw = str(work / "o_raw.mp3")
    await speak(text, CLASSIC, "+0%", "+0Hz", "+0%", raw)
    n = str(work / "o_norm.mp3")
    subprocess.run([FFMPEG, "-y", "-i", raw, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", n], check=True, capture_output=True)
    subprocess.run([FFMPEG, "-y", "-i", n, "-af", "silenceremove=stop_periods=-1:stop_duration=0.5:stop_threshold=-40dB", path], check=True, capture_output=True)


async def make_expressive(text, voice, path, work, tag):
    segs = delivery.plan(text, "casual")
    paths = [str(work / f"{tag}_{i:02d}.mp3") for i in range(len(segs))]
    gate = asyncio.Semaphore(3)

    async def one(i, sg):
        r, p, v = sg.prosody()
        async with gate:
            await speak(sg.text, voice, r, p, v, paths[i])
    await asyncio.gather(*(one(i, s) for i, s in enumerate(segs)))
    raw = str(work / f"{tag}_raw.mp3")
    delivery.join(paths, [s.pause_after for s in segs], raw, FFMPEG)
    subprocess.run([FFMPEG, "-y", "-i", raw, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", path], check=True, capture_output=True)


def _f0(w, lo, hi):
    import numpy as np
    w = w - w.mean()
    ac = np.correlate(w, w, "full")[len(w) - 1:]
    if ac[0] <= 0:
        return None
    k = lo + int(np.argmax(ac[lo:hi]))
    return 16000 / k if ac[k] / ac[0] > 0.45 else None          # None = not clearly voiced


def measure(path):
    """Proxies, not judgements. `between_phrase_*` is how much phrases differ from each other in pitch and loudness
    (what expressive delivery changes); `pitch_spread_semitones` is the overall pitch spread (mostly the voice's own intonation)."""
    import numpy as np
    out = subprocess.run([FFMPEG, "-i", path, "-af", "silencedetect=noise=-40dB:d=0.2", "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(m) for m in re.findall(r"silence_start: ([\d.]+)", out)]
    pauses = [float(m) for m in re.findall(r"silence_duration: ([\d.]+)", out)]
    raw = subprocess.run([FFMPEG, "-v", "quiet", "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    frame, hop, lo, hi = 640, 320, 16000 // 300, 16000 // 75

    def pitches(seg):
        return [f for i in range(0, len(seg) - frame, hop) if np.sqrt((seg[i:i + frame] ** 2).mean()) >= 0.02
                for f in [_f0(seg[i:i + frame], lo, hi)] if f]
    allf = pitches(x)
    if len(allf) < 20:
        return {"seconds": round(consistency.probe_duration(path) or 0, 2)}
    ref = statistics.median(allf)
    semis = [12 * np.log2(f / ref) for f in allf]
    bounds = [0.0] + [st + d for st, d in zip(starts, pauses)]
    ends = starts + [len(x) / 16000]
    med_p, loud = [], []
    for a_, b_ in zip(bounds, ends):
        seg = x[int(a_ * 16000):int(b_ * 16000)]
        fs = pitches(seg) if len(seg) > 16000 * 0.4 else []
        if len(fs) > 5:
            med_p.append(12 * np.log2(statistics.median(fs) / ref))
            loud.append(20 * np.log10(float(np.sqrt((seg ** 2).mean())) + 1e-9))
    sd = lambda v: round(float(np.std(v)), 2) if len(v) > 2 else None  # noqa: E731
    return {"pauses_over_200ms": len(pauses), "total_pause_s": round(sum(pauses), 2), "pitch_spread_semitones": round(float(np.std(semis)), 2),
            "phrases": len(med_p), "between_phrase_pitch_sd_semitones": sd(med_p), "between_phrase_loudness_sd_db": sd(loud),
            "seconds": round(consistency.probe_duration(path) or 0, 2)}


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Voice listening test</title>
<style>body{font:16px system-ui;max-width:760px;margin:20px auto;padding:0 14px;background:#f6f6f4;color:#222}.s{background:#fff;border-radius:8px;padding:14px;margin:0 0 16px}
.c{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:8px 0}.c b{width:24px}audio{height:34px}button{border:1px solid #999;background:#fff;border-radius:6px;padding:4px 9px;cursor:pointer}
button.on{background:#222;color:#fff}</style><h2>Which one sounds like a real person?</h2><p>Listen to each clip (same words, different delivery). Rate <b>1</b> = robotic / like an ad, <b>5</b> = natural and pleasant to keep listening to. Then press Download.</p><div id=m></div><button onclick=dl()>Download ratings</button>
<script>const D=__DATA__;let R=JSON.parse(localStorage.getItem('vr')||'{}');function set(k,v){R[k]=v;localStorage.setItem('vr',JSON.stringify(R));draw()}
function draw(){document.getElementById('m').innerHTML=D.map(s=>`<div class=s><p>${s.text}</p>${s.items.map(i=>`<div class=c><b>${i.label}</b><audio controls preload=none src="audio/${i.file}"></audio>${[1,2,3,4,5].map(n=>`<button class="${R[s.id+'/'+i.label]===n?'on':''}" onclick="set('${s.id}/${i.label}',${n})">${n}</button>`).join('')}</div>`).join('')}</div>`).join('')}
function dl(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(R)],{type:'application/json'}));a.download='voice_ratings_'+(prompt('Your name (letters only)')||'rater')+'.json';a.click()}draw()</script>"""


async def main(out: pathlib.Path, n: int):
    (out / "audio").mkdir(parents=True, exist_ok=True)
    work = out / "work"; work.mkdir(exist_ok=True)
    rows = json.loads(DATA.read_text())
    picks = [r for r in rows if r["kind"] == "explainer"][:1] + [r for r in rows if r["kind"] == "poem"] + [r for r in rows if r["kind"] == "story"]
    picks = picks[:n]
    rnd = random.Random(5)
    page, key, meas = [], {}, {}
    for si, r in enumerate(picks):
        text = consistency.speakable(r["script"])
        sid = f"s{si}"
        files = {"old": f"{sid}_old.mp3", "classic": f"{sid}_classic.mp3", "modern": f"{sid}_modern.mp3"}
        await make_old(text, str(out / "audio" / files["old"]), work)
        await make_expressive(text, CLASSIC, str(out / "audio" / files["classic"]), work, f"{sid}c")
        await make_expressive(text, MODERN, str(out / "audio" / files["modern"]), work, f"{sid}m")
        labels = ["A", "B", "C"]; order = list(files); rnd.shuffle(order)
        page.append({"id": sid, "text": r["topic"] + ": " + text[:110] + "…", "items": [{"label": l, "file": f"{sid}_{v}_blind.mp3"} for l, v in zip(labels, order)]})
        key[sid] = dict(zip(labels, order))
        for v in order:
            shutil.copy(out / "audio" / files[v], out / "audio" / f"{sid}_{v}_blind.mp3")
        meas[sid] = {v: measure(str(out / "audio" / files[v])) for v in files}
        print(sid, r["topic"], meas[sid], flush=True)
    for f in (out / "audio").glob("*_[oc][lm]*.mp3"):
        if "_blind" not in f.name:
            f.unlink()
    for f in list((out / "audio").glob("*_old.mp3")) + list((out / "audio").glob("*_modern.mp3")) + list((out / "audio").glob("*_classic.mp3")):
        if "_blind" not in f.name:
            f.unlink(missing_ok=True)
    # blind files are named by variant; rename so the page does not reveal it
    for sid, k in key.items():
        for label, v in k.items():
            (out / "audio" / f"{sid}_{v}_blind.mp3").rename(out / "audio" / f"{sid}_{label}.mp3")
    for s in page:
        for it in s["items"]:
            it["file"] = f"{s['id']}_{it['label']}.mp3"
    (out / "listen.html").write_text(PAGE.replace("__DATA__", json.dumps(page)))
    (out / "key.json").write_text(json.dumps(key))
    (out / "measurements.json").write_text(json.dumps(meas, indent=1))
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--scripts", type=int, default=3)
    a = ap.parse_args()
    asyncio.run(main(pathlib.Path(a.out), a.scripts))
