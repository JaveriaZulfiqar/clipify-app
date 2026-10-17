"""Makes the Edge-TTS control clips (the voice the app uses now: Ava, one request, 0.3 s pauses kept) for the voice bake-off. Run on a laptop with internet."""
import asyncio, json, pathlib, subprocess
import edge_tts

kit = pathlib.Path(__file__).parent
for s in json.loads((kit / "inputs" / "voice_scripts.json").read_text())["scripts"]:
    raw, norm, out = kit / "inputs" / "control" / "raw.mp3", kit / "inputs" / "control" / "norm.mp3", kit / "inputs" / "control" / f"{s['id']}__edge_ava.mp3"
    asyncio.run(edge_tts.Communicate(s["text"], "en-US-AvaMultilingualNeural").save(str(raw)))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", str(norm)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(norm), "-af", "silenceremove=stop_periods=-1:stop_duration=0.5:stop_silence=0.3:stop_threshold=-40dB", str(out)], check=True)
    print("control", out.name)
for p in ("raw.mp3", "norm.mp3"):
    (kit / "inputs" / "control" / p).unlink(missing_ok=True)
