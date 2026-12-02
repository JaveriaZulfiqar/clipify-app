"""Where does a render spend its time?  Run inside the worker container:

    python scripts/render_profile.py <project_id> [style] [--keep]

Reuses the project's latest saved voice-over and runs the same steps as tasks.assemble_video (transcribe, plan scenes, fetch
footage, build scenes, grade, captions), with a timer around each. Nothing is written to the database or to storage, and the
work folder is deleted afterwards unless --keep is given. Prints a table of seconds per step, so a speed-up can be measured instead
of guessed.
"""
import collections
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TIMES: dict[str, float] = collections.defaultdict(float)
COUNTS: dict[str, int] = collections.defaultdict(int)


def timed(label, fn):
    def wrapper(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            TIMES[label] += time.perf_counter() - t
            COUNTS[label] += 1
    return wrapper


def main(project_id: str, style: str = "storytelling", keep: bool = False) -> None:
    from app.database import SessionLocal
    from app.models import Artifact, ArtifactType, PipelineJob
    from app.services import clip_rerank, consistency, scene_plan, storage, stock_footage, video_assembly as va
    from app.services.transcription import transcribe_words
    from app.services.video_editing import plan_scenes, scene_text, words_to_word_srt
    from app.services.visual_effects import build_ass_filter, build_caption_ass, build_visual_filter

    # Time the expensive building blocks wherever they are called from.
    stock_footage.find_videos = timed("stock search (Pexels API, summed over threads)", stock_footage.find_videos)
    stock_footage.download_video = timed("stock download (summed over threads)", stock_footage.download_video)
    clip_rerank.rerank = timed("CLIP rerank", clip_rerank.rerank)
    from app.services import scene_render
    scene_render.frame_problem = timed("black-frame check", scene_render.frame_problem)
    scene_render.render_stock_scene = timed("ffmpeg scene encode", scene_render.render_stock_scene)
    scene_render.render_color_scene = timed("ffmpeg colour scene", scene_render.render_color_scene)
    real_run = subprocess.run

    def run(cmd, *a, **k):
        t = time.perf_counter()
        try:
            return real_run(cmd, *a, **k)
        finally:
            name = Path(cmd[0]).name if isinstance(cmd, (list, tuple)) and cmd else "cmd"
            TIMES[f"ffmpeg call ({name})"] += time.perf_counter() - t
            COUNTS[f"ffmpeg call ({name})"] += 1
    subprocess.run = run
    va.subprocess.run = run

    db = SessionLocal()
    job = db.query(PipelineJob).filter(PipelineJob.project_id == project_id).order_by(PipelineJob.created_at.desc()).first()
    if job is None:
        sys.exit("no pipeline job for that project")
    voice = (db.query(Artifact).filter(Artifact.job_id == job.id, Artifact.type == ArtifactType.voice)
             .order_by(Artifact.version_number.desc()).first())
    if voice is None:
        sys.exit("that project has no voice-over")

    wd = Path(tempfile.mkdtemp(prefix="profile_"))
    steps: list[tuple[str, float]] = []
    t_all = time.perf_counter()

    def step(name, fn):
        t = time.perf_counter()
        out = fn()
        steps.append((name, time.perf_counter() - t))
        return out

    voice_path = str(wd / "voice.mp3")
    step("download voice", lambda: storage.download_to_path(storage.key_from_storage_url(voice.storage_url), voice_path))
    lang = (voice.metadata_json or {}).get("language")
    words = step("transcribe (Whisper)", lambda: transcribe_words(voice_path, language=lang))
    script_text = (voice.metadata_json or {}).get("script_text") or ""
    if script_text:
        consistency.snap_to_script(words, script_text)
    audio_seconds = consistency.probe_duration(voice_path)
    scenes = plan_scenes(words, style)
    print(f"voice {audio_seconds:.1f}s, {len(words)} words, {len(scenes)} scenes, style={style}")
    visuals = step("plan footage (LLM)", lambda: scene_plan.plan_visuals([scene_text(s) for s in scenes], script_text[:300]))

    raw = str(wd / "raw.mp4")
    from app.services.visual_effects import build_grade_filter
    step("build scenes (graded) + join + mux", lambda: va.assemble_scenes(scenes, voice_path, raw, work_dir=str(wd), visuals=visuals, zoom=True,
                                                                       grade=build_grade_filter(0.0, 1.0, 1.0)))

    srt = words_to_word_srt(words)
    ass = wd / "captions.ass"
    ass.write_text(build_caption_ass(srt, "bold", "bottom", None, None, platform="youtube"))
    ffmpeg = va.FFMPEG
    graded, final = str(wd / "graded.mp4"), str(wd / "final.mp4")
    from app.services import encode
    step("captions (final.mp4; graded.mp4 is a copy)", lambda: encode.caption_only(raw, build_ass_filter(str(ass)), graded, final, ffmpeg))

    total = time.perf_counter() - t_all
    print("\n== steps (seconds)")
    for name, s in steps:
        print(f"{s:7.1f}  {name}")
    print(f"{total:7.1f}  TOTAL  (video is {audio_seconds:.0f}s long)")
    for name, f in (("graded.mp4", graded), ("final.mp4", final)):
        def dur(sel):
            return real_run(["ffprobe", "-v", "error", "-select_streams", sel, "-show_entries", "stream=duration", "-of", "csv=p=0", f],
                            capture_output=True, text=True).stdout.strip()
        v, a = dur("v:0"), dur("a:0")
        flag = "" if v and a and abs(float(v) - float(a)) < 0.5 else "   <-- PICTURE AND SOUND DIFFER"
        print(f"   {name}: picture {v}s, sound {a}s{flag}")
    print("\n== inside 'build scenes' (summed over calls)")
    for label, s in sorted(TIMES.items(), key=lambda kv: -kv[1]):
        print(f"{s:7.1f}  {label}  x{COUNTS[label]}")
    if keep:
        print("kept:", wd)
    else:
        import shutil
        shutil.rmtree(wd, ignore_errors=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    main(args[0], args[1] if len(args) > 1 else "storytelling", keep="--keep" in sys.argv)
