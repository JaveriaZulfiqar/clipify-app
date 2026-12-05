import asyncio
import logging
import os
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import PipelineJob, Artifact, ArtifactType, PipelineStage, PipelineStatus, PublishJob, PublishStatus, Account, Project, BrandKit, User
from app.services import storage, clip_checks, stock_footage, consistency, scene_plan, output_validation, encode
from app.services.artifacts import save_artifact
from app.services.transcription import transcribe_words, WordTiming
from app.services.video_editing import plan_scenes, words_to_srt, words_to_word_srt, scenes_to_srt, scene_text
from app.services.video_assembly import assemble_scenes, uses_fast_path, normalize_clip_for_concat, splice_clips, generate_segment_clip, _fit_to_duration
from app.services.translation import translate_lines, LANGUAGE_LABELS
from app.services.visual_effects import build_visual_filter, build_grade_filter, build_caption_ass, build_ass_filter, build_watermark_filter, build_watermark_image_filter_complex, EXPORT_ASPECT_FILTERS
from app.services.highlight_detection import pick_highlight_segments, clip_command
from app.services.ws_events import publish_progress
from app.services.token_refresh import get_valid_google_access_token, GoogleReauthRequired
from app.services.youtube_publish import upload_video, set_thumbnail, explain_thumbnail_error
from app.services.facebook_publish import upload_reel
from app.services.analytics import pull_youtube_stats, pull_facebook_stats

log = logging.getLogger(__name__)

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def _probe_duration(path: str) -> float:
    result = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def _is_auth_error(platform: str, exc: Exception) -> bool:
    """Distinguishes "this account needs reconnecting" from any other publish
    failure (bad video file, network blip, rate limit) so needs_reauth only
    flips on failures a reconnect would actually fix. Both SDKs surface auth
    failures as plain strings rather than a typed exception, so this matches
    on the error text each one is documented to return.
    """
    message = str(exc)
    if isinstance(exc, GoogleReauthRequired):
        return True
    if platform == "youtube":
        # Raised directly by get_valid_google_access_token, or by the
        # googleapiclient HttpError string form (e.g. "<HttpError 401 ...>").
        return "refresh token" in message.lower() or "401" in message or "invalid_grant" in message
    if platform == "facebook":
        # Graph API's standard auth-failure shape: {"error": {"type": "OAuthException", "code": 190, ...}}
        return "OAuthException" in message or '"code": 190' in message or "code\":190" in message
    return False


@celery_app.task(name="app.tasks.ping")
def ping() -> str:
    """Infra smoke-test task — confirms the worker is consuming from Redis correctly."""
    return "pong"


@celery_app.task(name="app.tasks.assemble_video", bind=True)
def assemble_video(
    self,
    job_id: str,
    style: str = "storytelling",
    platform: str = "youtube",
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    zoom: bool = True,
    caption_style: str = "bold",
    caption_position: str = "bottom",
    caption_font: str | None = None,
    caption_font_size: int | None = None,
    ai_video_scenes: bool = False,
    # Independent of the voiceover's own spoken language — e.g. a Korean
    # voice with English captions. None/unset or equal to the voice's own
    # language means "no translation, same-language captions" (today's
    # default behavior, unchanged).
    subtitle_language: str | None = None,
    # None/unset (default) = today's stock/AI-video scenes, unchanged.
    # "avatar" or "photoreal" replaces every scene's footage with a single
    # shared AI presenter lip-synced to that scene's own slice of the real
    # voiceover (presenter.py) — best-effort, silently has no effect if
    # HF_TOKEN isn't configured or the free Space is unavailable, same as
    # ai_video_scenes.
    presenter_style: str | None = None,
    # Photoreal lip-sync at lower resolution and frame rate: ~3x quicker.
    presenter_fast: bool = False,
    presenter_character: str | None = None,
    # "none" (hard cuts) or "crossfade" (0.2 s dissolves between scenes).
    transition: str = "none",
    sfx: str = "none",
    sfx_volume: int = 50,
):
    """Faceless-reel assembly (Module 5+6+7 merged): transcribe the project's
    latest voiceover, plan scene cuts from the pacing rules for `style`,
    composite scenes in MoviePy, then a single FFmpeg pass for aspect ratio,
    zoom, color grading, and caption burn-in. Runs on a Celery worker — see
    the Phase 2 load test in the plan for why this can never be inline in a
    request handler (multi-minute even for short clips on CPU-only infra).
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/video_jobs/{job_id}")
    t_start = time.perf_counter()
    marks: dict[str, float] = {}
    try:
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job is None:
            raise ValueError(f"PipelineJob {job_id} not found")

        job.status = PipelineStatus.running
        job.current_stage = PipelineStage.assembly
        db.commit()
        publish_progress(job_id, "assembly", "Starting video assembly…")

        # platform in (chosen, None) — None covers artifacts saved before
        # per-platform tagging existed. On a "both" project this keeps the
        # YouTube assembly from picking up a Facebook voice generated more
        # recently (plain "latest voice artifact" would do exactly that).
        voice_artifact = (
            db.query(Artifact)
            .filter(
                Artifact.job_id == job.id,
                Artifact.type == ArtifactType.voice,
                (Artifact.platform == platform) | (Artifact.platform.is_(None)),
            )
            .order_by(Artifact.version_number.desc())
            .first()
        )
        if voice_artifact is None:
            raise ValueError("No voiceover found for this project — generate one before assembling video")

        work_dir.mkdir(parents=True, exist_ok=True)
        voice_path = str(work_dir / "voice.mp3")
        storage.download_to_path(storage.key_from_storage_url(voice_artifact.storage_url), voice_path)

        publish_progress(job_id, "transcribe", "Listening to your voiceover…")
        voice_language = (voice_artifact.metadata_json or {}).get("language")
        # Timings come from the voice WITHOUT background music when the voice step kept one (same length, same moments):
        # word starts and ends are heard far more exactly without music under them.
        clean_voice_path = None
        clean_url = (voice_artifact.metadata_json or {}).get("clean_voice_url")
        if clean_url:
            try:
                clean_voice_path = str(work_dir / "clean_voice.mp3")
                storage.download_to_path(storage.key_from_storage_url(clean_url), clean_voice_path)
            except Exception:  # noqa: BLE001  (fall back to the mixed voice)
                clean_voice_path = None
        words = transcribe_words(clean_voice_path or voice_path, language=voice_language)
        if not words:
            raise ValueError("Transcription produced no words — voiceover may be silent or unreadable")
        # Whisper hears the voiceover; the script is what the voice actually read.
        # Where a heard word differs from the script word in the same place, the
        # script wins — so captions and scene text don't carry mis-hearings.
        spoken_script = (voice_artifact.metadata_json or {}).get("script_text") or ""
        words_fixed, caption_match = consistency.snap_to_script(words, spoken_script) if spoken_script else (0, None)
        # Whisper can drop the last sentence under the background music. The
        # video must still last as long as the voice, or the final mux (-shortest)
        # cuts the end of the narration: add the missing words to the captions
        # and stretch the last scene to the end of the audio.
        audio_seconds = consistency.probe_duration(voice_path)
        words_fixed += consistency.fill_missing_tail(words, spoken_script, audio_seconds) if spoken_script else 0
        marks["listen"] = time.perf_counter() - t_start
        scenes = plan_scenes(words, style)
        if audio_seconds and scenes and scenes[-1].end < audio_seconds - 0.2:
            scenes[-1].end = audio_seconds
        publish_progress(job_id, "scenes", f"Planned {len(scenes)} scenes — pulling in footage…")

        # One batched call decides what to show in every scene. It runs while
        # the presenter portrait is being made, so it adds no waiting time.
        from concurrent.futures import ThreadPoolExecutor
        topic_hint = ((voice_artifact.metadata_json or {}).get("script_text") or "")[:500]
        visuals_pool = ThreadPoolExecutor(max_workers=1)
        visuals_future = visuals_pool.submit(scene_plan.plan_visuals, [scene_text(s) for s in scenes], topic_hint)

        # One shared portrait for the whole video (not one per scene) so the
        # same presenter face appears in every cut — generated once here,
        # before the per-scene loop, rather than inside it.
        presenter_portrait_path: str | None = None
        if presenter_style:
            from app.services import presenter as presenter_service
            candidate = work_dir / "presenter_portrait.jpg"
            if presenter_service.generate_presenter_portrait(presenter_style, candidate, presenter_character):
                presenter_portrait_path = str(candidate)
            # else: presenter_style silently has no effect this run — same
            # graceful-degradation as ai_video_scenes without an HF_TOKEN.

        try:
            visuals = visuals_future.result(timeout=60)
        except Exception:
            visuals = None
        visuals_pool.shutdown(wait=False)

        raw_path = str(work_dir / "raw.mp4")
        stock_ids: list = []
        sources: list = []
        presenter_arg = presenter_style if presenter_portrait_path else None
        # Plain footage scenes are colour-graded as each one is built (in parallel); the presenter / AI-video route is not, so it
        # still gets the whole-video grading pass below.
        graded_per_scene = uses_fast_path(ai_video_scenes, presenter_arg, presenter_portrait_path, voice_path)
        assemble_scenes(
            scenes, voice_path, raw_path, work_dir=str(work_dir),
            on_progress=lambda i, n: publish_progress(job_id, "scenes", f"Rendering scene {i}/{n}…"),
            ai_video_enabled=ai_video_scenes,
            presenter_style=presenter_arg,
            presenter_portrait_path=presenter_portrait_path,
            presenter_slot="bottom" if caption_position == "top" else "top",
            stock_ids_out=stock_ids,
            presenter_fast=presenter_fast,
            visuals=visuals, sources_out=sources, transition=transition,
            sfx=sfx, sfx_volume=sfx_volume, zoom=zoom,
            grade=build_grade_filter(brightness, contrast, saturation) if graded_per_scene else "",
            presenter_audio=clean_voice_path,
        )

        marks["scenes"] = time.perf_counter() - t_start
        srt_path = str(work_dir / "captions.srt")
        source_lang = voice_language or "en"
        target_lang = subtitle_language or source_lang
        if target_lang != source_lang:
            # Translated captions can't keep the source audio's per-word
            # timings (the target language's word count/order don't match),
            # so this is one cue per scene rather than words_to_word_srt's
            # per-word or words_to_srt's per-N-seconds grouping — still
            # synced to real scene boundaries, just not sub-divided further.
            publish_progress(job_id, "captions", f"Translating captions to {LANGUAGE_LABELS.get(target_lang, target_lang)}…")
            original_texts = [scene_text(s) for s in scenes]
            translated_texts = translate_lines(original_texts, LANGUAGE_LABELS.get(target_lang, target_lang))
            srt_text = scenes_to_srt(scenes, translated_texts)
        else:
            publish_progress(job_id, "captions", "Syncing captions to every word…")
            srt_text = words_to_word_srt(words) if caption_style == "bold" else words_to_srt(words)
        Path(srt_path).write_text(srt_text)
        ass_path = str(work_dir / "captions.ass")
        Path(ass_path).write_text(build_caption_ass(srt_text, caption_style, caption_position, caption_font, caption_font_size, platform=platform))

        publish_progress(job_id, "encoding", "Adding color grading and encoding your reel…")
        # graded.mp4 (colour/zoom/aspect, no captions) stays a sibling file so anything that needs a clean frame later (thumbnails,
        # the "replace a section" edit) does not get caption text burned into it. Both files come out of ONE FFmpeg run that
        # decodes and filters the video once (services/encode.py); two separate passes cost 120 s on a 66 s video.
        graded_path = str(work_dir / "graded.mp4")
        final_path = str(work_dir / "final.mp4")
        if graded_per_scene:
            encode.caption_only(raw_path, build_ass_filter(ass_path), graded_path, final_path, FFMPEG)
        else:
            encode.grade_and_caption(
                raw_path, build_visual_filter(platform, brightness, contrast, saturation, zoom), build_ass_filter(ass_path),
                graded_path, final_path, FFMPEG,
            )

        marks["encode"] = time.perf_counter() - t_start
        # Integrity check of the file the user will get (size, fps, codecs, audio
        # present, as long as the voice). A file that is unusable fails the render
        # here instead of being uploaded; smaller differences are recorded below
        # and shown on the Video page.
        validation = output_validation.validate_video(final_path, voice_seconds=consistency.probe_duration(voice_path))
        if validation["critical"]:
            raise ValueError("The rendered video is unusable: " + "; ".join(validation["critical"]))
        if validation["problems"]:
            publish_progress(job_id, "check", "Render check: " + validation["problems"][0])

        # Brand Kit intro/outro — spliced onto the captioned final_path, not
        # graded_path, so graded.mp4 (what thumbnail generation reads frames
        # from) stays just the actual content, never a chance of landing a
        # thumbnail frame on branding instead of the video itself. Best-effort:
        # a clip without an audio track (common for a quick intro screen) will
        # fail splice_clips' concat filter — caught below so the job still
        # finishes with the un-spliced video rather than failing outright.
        project = db.query(Project).filter(Project.id == job.project_id).first()
        if project and project.brand_kit_id:
            brand_kit = db.query(BrandKit).filter(BrandKit.id == project.brand_kit_id).first()
            if brand_kit and (brand_kit.intro_url or brand_kit.outro_url):
                try:
                    publish_progress(job_id, "branding", "Adding your intro/outro…")
                    parts = []
                    if brand_kit.intro_url:
                        intro_raw = str(work_dir / "intro_raw.mp4")
                        storage.download_to_path(storage.key_from_storage_url(brand_kit.intro_url), intro_raw)
                        intro_norm = str(work_dir / "intro_norm.mp4")
                        normalize_clip_for_concat(intro_raw, intro_norm)
                        parts.append(intro_norm)
                    main_norm = str(work_dir / "main_norm.mp4")
                    normalize_clip_for_concat(final_path, main_norm)
                    parts.append(main_norm)
                    if brand_kit.outro_url:
                        outro_raw = str(work_dir / "outro_raw.mp4")
                        storage.download_to_path(storage.key_from_storage_url(brand_kit.outro_url), outro_raw)
                        outro_norm = str(work_dir / "outro_norm.mp4")
                        normalize_clip_for_concat(outro_raw, outro_norm)
                        parts.append(outro_norm)
                    if len(parts) > 1:
                        branded_path = str(work_dir / "branded.mp4")
                        splice_clips(parts, branded_path)
                        final_path = branded_path
                except Exception:
                    pass  # keep the un-spliced final_path

        publish_progress(job_id, "uploading", "Saving your video…")
        storage.ensure_bucket()
        # A fresh folder per version, so earlier renders stay playable in the
        # project's history instead of being overwritten by the latest edit.
        version_dir = f"video/{job.project_id}/{job_id}/{uuid.uuid4().hex[:8]}"
        key = f"{version_dir}/final.mp4"
        storage_url = storage.upload_file(final_path, key, content_type="video/mp4")
        try:
            storage.upload_file(graded_path, f"{version_dir}/graded.mp4", content_type="video/mp4")
        except Exception:
            pass  # best-effort — thumbnail generation falls back to final.mp4 if this is missing

        voice_seconds = consistency.probe_duration(voice_path)
        video_seconds = consistency.probe_duration(graded_path)
        quality = {
            "prompt_version": consistency.PROMPT_VERSION,
            "stock_scenes": sum(1 for x in sources if x == "stock"),
            "ai_scenes": sum(1 for x in sources if x == "ai"),
            "fallback_scenes": sum(1 for x in sources if x == "color"),
            "footage_plan": bool(visuals),
            "transition": transition,
            "sfx": sfx, "sfx_volume": sfx_volume,
            # Seconds since the render started, at the end of each stage (so the slow stage is visible, not guessed).
            "timings_s": {k: round(v, 1) for k, v in marks.items()},
            "captions_fixed": words_fixed,
            "caption_match": round(caption_match, 3) if caption_match is not None else None,
            "length_gap_s": round(abs((video_seconds or 0) - (voice_seconds or 0)), 2) if (video_seconds and voice_seconds) else None,
            "pace_warning": (voice_artifact.metadata_json or {}).get("pace_warning"),
            "validation": {"passed": validation["passed"], "problems": validation["problems"], "checks": validation["checks"]},
        }
        save_artifact(db, job, "assembly", ArtifactType.video, storage_url, metadata={
            "quality": quality,
            "style": style, "platform": platform, "scene_count": len(scenes), "word_count": len(words),
            "brightness": brightness, "contrast": contrast, "saturation": saturation, "zoom": zoom,
            "caption_style": caption_style, "caption_position": caption_position,
            "caption_font": caption_font, "caption_font_size": caption_font_size,
            "version_note": "Original render" + (" · AI scenes" if ai_video_scenes else "") + (f" · {presenter_style} presenter" if presenter_portrait_path else ""),
            "ai_video_scenes": ai_video_scenes,
            "presenter_style": presenter_style if presenter_portrait_path else None,
            "presenter_fast": bool(presenter_fast and presenter_portrait_path),
            "voice_language": source_lang, "subtitle_language": target_lang,
            # Kept so a later spelling/position fix (recaption_video) can
            # re-burn without re-transcribing the voiceover from scratch.
            "captions_srt": srt_text,
            # Kept so a later visual fix (regenerate_scene) can redo one
            # scene's footage without re-transcribing or re-planning cuts —
            # each scene's real time range plus the text it was sourced from,
            # not which specific stock/AI clip was picked (regenerating is
            # exactly the case where that source should change).
            "scenes": [
                {"index": i, "start": s.start, "end": s.end, "text": scene_text(s),
                 "stock_id": stock_ids[i] if i < len(stock_ids) else None,
                 "visual": (visuals[i] if visuals and i < len(visuals) else None)}
                for i, s in enumerate(scenes)
            ],
        }, platform=platform)
        # save_artifact() defaults job.status to "running" (it's a generic
        # per-stage helper) — this task is the terminal step of the merged
        # 5+6+7 pipeline, so the job is actually done once this succeeds.
        job.current_stage = PipelineStage.done
        job.status = PipelineStatus.complete
        db.commit()
        publish_progress(job_id, "done", "Your reel is ready.")
        return {"status": "complete", "storage_url": storage_url}

    except subprocess.CalledProcessError as e:
        db.rollback()
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job:
            job.status = PipelineStatus.failed
            db.commit()
        publish_progress(job_id, "failed", "Rendering failed.")
        raise RuntimeError(f"ffmpeg failed: {e.stderr.decode(errors='ignore')}") from e
    except Exception:
        db.rollback()
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        if job:
            job.status = PipelineStatus.failed
            db.commit()
        publish_progress(job_id, "failed", "Rendering failed.")
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.repurpose_video", bind=True)
def repurpose_video(self, user_id: str, upload_key: str, max_segments: int = 5, file_name: str = ""):
    """Long-form -> shorts (Phase 7). Transcribes an uploaded video, asks
    Groq to pick highlight segments (highlight_detection.py), then trims +
    crops + captions each one — reusing the same visual_effects pipeline as
    the topic-to-script flow. Each kept segment becomes a normal Project +
    Artifact so the rest of the app (Publish, Export, ProjectVersions)
    treats it exactly like any generated video. A segment that fails to
    extract is skipped rather than failing the whole batch — one bad clip
    shouldn't cost the others.
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/repurpose_jobs/{self.request.id}")
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        source_path = str(work_dir / "source.mp4")
        storage.download_to_path(upload_key, source_path)

        def step(text: str, done: int = 0, total: int = 0, made: list | None = None):
            # Shown on the page ("Making clip 2 of 5"), and the clips made so far survive the person leaving the page.
            self.update_state(state="PROGRESS", meta={"step": text, "done": done, "total": total, "projects": made or []})

        step("Listening to the video")
        # 16 kHz mono WAV is what Whisper reads anyway: no MP3 encode to wait for.
        audio_path = str(work_dir / "audio.wav")
        subprocess.run(
            [FFMPEG, "-y", "-i", source_path, "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", audio_path],
            check=True, capture_output=True,
        )

        words = transcribe_words(audio_path)
        if not words:
            raise ValueError("Could not transcribe any speech from this upload")

        step("Choosing the best moments")
        segments = asyncio.run(pick_highlight_segments(words, max_segments))
        if not segments:
            raise ValueError("Could not find any highlight segments in this video")

        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ValueError("User not found")

        created: list[dict] = []
        for i, seg in enumerate(segments):
            step(f"Making clip {i + 1} of {len(segments)}", i, len(segments), created)
            try:
                # Rebase word timings to the trimmed clip's own zero point —
                # the caption filter times against the trimmed file, not the
                # original upload's absolute timeline.
                rebased = [
                    WordTiming(word=w.word, start=w.start - seg.start, end=w.end - seg.start)
                    for w in words if seg.start <= w.start <= seg.end
                ]
                clip_srt_text = words_to_word_srt(rebased) if rebased else ""
                clip_ass_path = str(work_dir / f"clip_{i}.ass")
                Path(clip_ass_path).write_text(build_caption_ass(clip_srt_text, "bold", "bottom"))

                clip_final = str(work_dir / f"clip_{i}_final.mp4")
                vf = f"{build_visual_filter('youtube')},{build_ass_filter(clip_ass_path)}"
                subprocess.run(clip_command(FFMPEG, source_path, seg.start, seg.end, vf, clip_final, encode.FINAL_PRESET),
                               check=True, capture_output=True)

                project = Project(user_id=user.id, title=seg.title or f"Repurposed clip {i + 1}", platform="youtube")
                db.add(project)
                db.flush()
                job = PipelineJob(project_id=project.id, current_stage=PipelineStage.input, status=PipelineStatus.pending)
                db.add(job)
                db.flush()

                storage.ensure_bucket()
                key = f"video/{project.id}/{job.id}/final.mp4"
                storage_url = storage.upload_file(clip_final, key, content_type="video/mp4")
                save_artifact(db, job, "assembly", ArtifactType.video, storage_url, metadata={
                    "source": "repurpose", "reason": seg.reason,
                    "source_start": seg.start, "source_end": seg.end,
                    "batch": self.request.id, "file_name": file_name[:200],
                })
                job.current_stage = PipelineStage.done
                job.status = PipelineStatus.complete
                db.commit()

                created.append({"project_id": str(project.id), "title": project.title, "reason": seg.reason,
                                "source_start": seg.start, "source_end": seg.end})
            except Exception:
                log.exception("repurpose: clip %s of %s failed", i + 1, len(segments))
                db.rollback()
                continue

        if not created:
            raise ValueError("None of the suggested segments could be extracted")

        return {"status": "complete", "projects": created}
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.export_video_variant", bind=True, max_retries=1)
def export_video_variant(self, artifact_id: str, aspect_ratio: str):
    """Re-crops an already-assembled video into a cross-posting aspect ratio
    (square, landscape) — a single ffmpeg pass on an existing short clip, not
    a full re-assembly (no re-transcription, no MoviePy composition), but
    still routed through Celery rather than inline since any video encode on
    this CPU-only infra is exactly the kind of thing the Phase 2 load test
    said never belongs in a request handler.
    Polled via Celery's own AsyncResult (see export.py) rather than a new DB
    table — this doesn't advance a PipelineJob's stage, it's a side artifact.
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/export_jobs/{self.request.id}")
    try:
        if aspect_ratio not in EXPORT_ASPECT_FILTERS:
            raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")

        artifact = db.query(Artifact).filter(Artifact.id == artifact_id).first()
        if artifact is None:
            raise ValueError(f"Artifact {artifact_id} not found")
        job = db.query(PipelineJob).filter(PipelineJob.id == artifact.job_id).first()

        work_dir.mkdir(parents=True, exist_ok=True)
        source_path = str(work_dir / "source.mp4")
        storage.download_to_path(storage.key_from_storage_url(artifact.storage_url), source_path)

        output_path = str(work_dir / "export.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-i", source_path, "-vf", EXPORT_ASPECT_FILTERS[aspect_ratio],
             "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", output_path],
            check=True, capture_output=True,
        )

        # ffmpeg has been observed to exit 0 here while still leaving a
        # truncated file behind (missing moov atom) — reproducible only
        # through the actual Celery worker, not a standalone run, so it's
        # some worker-specific timing/resource condition rather than a
        # command bug. Rather than chase that further, verify the output is
        # actually a playable file before trusting it: a bad file gets one
        # retry (cheap — this is a short re-encode of an already-assembled
        # clip), and only reports failure to the user if it's still broken
        # afterward, instead of ever handing back a "successful" download
        # that doesn't play.
        probe = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", output_path],
            capture_output=True, text=True,
        )
        if probe.returncode != 0 or not probe.stdout.strip():
            reason = probe.stderr.strip() or "ffprobe reported no duration"
            if self.request.retries < self.max_retries:
                raise self.retry(countdown=3, exc=RuntimeError(f"Export produced an invalid file: {reason}"))
            raise RuntimeError(f"Export produced an invalid file after retry: {reason}")

        storage.ensure_bucket()
        key = f"export/{job.project_id}/{artifact.id}/{aspect_ratio.replace(':', 'x')}.mp4"
        storage_url = storage.upload_file(output_path, key, content_type="video/mp4")

        export_artifact = save_artifact(db, job, "export", ArtifactType.video, storage_url, metadata={
            "aspect_ratio": aspect_ratio, "source_artifact_id": str(artifact.id),
        }, platform=artifact.platform)
        return {"status": "complete", "storage_url": storage_url, "artifact_id": str(export_artifact.id)}

    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffmpeg failed: {e.stderr.decode(errors='ignore')}") from e
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.recaption_video", bind=True, max_retries=1)
def recaption_video(
    self, artifact_id: str, srt_text: str, caption_style: str = "bold", caption_position: str = "bottom",
    caption_font: str | None = None, caption_font_size: int | None = None,
    caption_y: float | None = None,
):
    """Fixes a caption typo or moves/restyles captions without re-running
    transcription or scene assembly — burns the (user-edited) SRT onto the
    pre-caption "graded.mp4" sibling assemble_video already saves for
    exactly this kind of reuse (see its own comment). Same shape as
    export_video_variant: one ffmpeg pass on an existing clip, on Celery per
    the Phase 2 load-test rule.

    Saves as a NEW "assembly"-stage video Artifact (not "export", unlike the
    aspect-ratio variant above) — a caption fix is a genuine correction to
    the video, so it should become the version Publish/Export pick up next,
    not a side output alongside the uncorrected original.
    """
    # ultrafast + crf 29: ~20 s instead of ~52 s on the 2-vCPU box for a 75 s
    # 1080x1920 clip, at about the same file size as the veryfast default.
    db = SessionLocal()
    work_dir = Path(f"/tmp/recaption_jobs/{self.request.id}")
    try:
        artifact = db.query(Artifact).filter(Artifact.id == artifact_id).first()
        if artifact is None:
            raise ValueError(f"Artifact {artifact_id} not found")
        job = db.query(PipelineJob).filter(PipelineJob.id == artifact.job_id).first()

        work_dir.mkdir(parents=True, exist_ok=True)
        source_path = str(work_dir / "source.mp4")
        key = storage.key_from_storage_url(artifact.storage_url)
        graded_key = key[: -len("final.mp4")] + "graded.mp4" if key.endswith("final.mp4") else key
        try:
            storage.download_to_path(graded_key, source_path)
        except Exception:
            # No clean sibling (older artifact, or it failed to upload at
            # assembly time) — re-captioning a captioned file just double
            # burns old text underneath the new, but that's still strictly
            # better than failing the whole edit outright.
            storage.download_to_path(key, source_path)

        ass_path = str(work_dir / "captions.ass")
        Path(ass_path).write_text(build_caption_ass(srt_text, caption_style, caption_position, caption_font, caption_font_size, caption_y, platform=artifact.platform))

        output_path = str(work_dir / "recaptioned.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-i", source_path,
             "-vf", build_ass_filter(ass_path),
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "29", "-c:a", "copy", output_path],
            check=True, capture_output=True,
        )

        probe = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", output_path],
            capture_output=True, text=True,
        )
        if probe.returncode != 0 or not probe.stdout.strip():
            reason = probe.stderr.strip() or "ffprobe reported no duration"
            if self.request.retries < self.max_retries:
                raise self.retry(countdown=3, exc=RuntimeError(f"Recaption produced an invalid file: {reason}"))
            raise RuntimeError(f"Recaption produced an invalid file after retry: {reason}")

        storage.ensure_bucket()
        version_dir = f"video/{job.project_id}/{job.id}/{uuid.uuid4().hex[:8]}"
        new_key = f"{version_dir}/final.mp4"
        storage_url = storage.upload_file(output_path, new_key, content_type="video/mp4")
        # Carry the clean (caption-free) sibling forward too, so a second
        # edit later still has one to start from instead of double-burning.
        # source_path is that same graded content, already downloaded above
        # — just re-upload it under the new artifact's key, no re-fetch.
        try:
            storage.upload_file(source_path, f"{version_dir}/graded.mp4", content_type="video/mp4")
        except Exception:
            pass

        old_meta = dict(artifact.metadata_json or {})
        old_meta.update({
            "caption_style": caption_style, "caption_position": caption_position,
            "caption_font": caption_font, "caption_font_size": caption_font_size, "caption_y": caption_y,
            "captions_srt": srt_text, "recaptioned_from": str(artifact.id),
            "version_note": f"Captions edited ({caption_style}, {caption_position})",
        })
        new_artifact = save_artifact(db, job, "assembly", ArtifactType.video, storage_url, metadata=old_meta, platform=artifact.platform)
        # save_artifact's stage="assembly" branch sets job.status back to
        # "running" (it's a generic per-stage helper, not aware this is a
        # correction to an already-finished job) — restore "done" the same
        # way assemble_video's own tail does, or Video Assembly perpetually
        # shows "still rendering" after any caption edit even though this
        # task has already finished successfully.
        job.current_stage = PipelineStage.done
        job.status = PipelineStatus.complete
        db.commit()
        return {"status": "complete", "storage_url": storage_url, "artifact_id": str(new_artifact.id)}

    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffmpeg failed: {e.stderr.decode(errors='ignore')}") from e
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


NOVELTY_MIN = 0.22  # see clip_checks.novelty — below this the new footage looks like the old


@celery_app.task(name="app.tasks.regenerate_scene", bind=True, max_retries=1)
def regenerate_scene(
    self, artifact_id: str, start: float, end: float, prompt: str,
    ai_video_enabled: bool | None = None, scene_index: int | None = None,
    replacement_key: str | None = None,
):
    """Redoes one scene's — or an arbitrary [start, end) time range's —
    visuals only, without touching the voiceover, captions, or anything
    outside that range. The video-only portions before/after [start, end)
    are trimmed straight out of the existing graded (pre-caption) sibling,
    not regenerated, so they come out pixel-identical to what's already
    there; only the requested range gets a freshly generated clip (same
    AI-video -> Pexels -> solid-color chain assembly time uses, see
    video_assembly.generate_segment_clip). Same shape as recaption_video:
    one targeted edit on top of an already-assembled video, saved as a new
    "assembly" version.
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/regen_jobs/{self.request.id}")
    try:
        artifact = db.query(Artifact).filter(Artifact.id == artifact_id).first()
        if artifact is None:
            raise ValueError(f"Artifact {artifact_id} not found")
        job = db.query(PipelineJob).filter(PipelineJob.id == artifact.job_id).first()
        meta = dict(artifact.metadata_json or {})

        work_dir.mkdir(parents=True, exist_ok=True)
        graded_path = str(work_dir / "graded.mp4")
        key = storage.key_from_storage_url(artifact.storage_url)
        graded_key = key[: -len("final.mp4")] + "graded.mp4" if key.endswith("final.mp4") else key
        try:
            storage.download_to_path(graded_key, graded_path)
        except Exception:
            # No clean sibling (older artifact) — falls back to the
            # captioned file, same trade-off recaption_video accepts in the
            # same situation (old captions double up under new ones there;
            # here the replaced segment just won't line up with any
            # already-burned caption text, which is the best available
            # option rather than failing the edit outright).
            storage.download_to_path(key, graded_path)

        total_duration = _probe_duration(graded_path)
        start = max(0.0, min(start, total_duration))
        end = max(start + 0.1, min(end, total_duration))
        duration = end - start

        ai_enabled = meta.get("ai_video_scenes", False) if ai_video_enabled is None else ai_video_enabled
        if replacement_key:
            # The user supplied their own footage for this range: cover-crop
            # it to 9:16 and trim/loop it to exactly the range's length,
            # starting from its first frame — no generation involved.
            replacement_path = work_dir / "replacement_src"
            storage.download_to_path(replacement_key, str(replacement_path))
            new_clip = _fit_to_duration(replacement_path, duration, random_start=False)
        else:
            new_clip = None
        new_silent_path = str(work_dir / "new_segment.mp4")
        novelty_score, new_stock_id = None, None
        if new_clip is None:
            # The replacement must look clearly different from what is being
            # replaced: skip the stock clip(s) used there, and if a candidate
            # still looks too similar, try the next-best one (up to 5).
            # A typed description is turned into a proper stock search query;
            # a scene's own stored text is already keyword-ready.
            search_text = stock_footage.query_from_description(prompt) if scene_index is None else prompt
            range_ids = {m["stock_id"] for m in (meta.get("scenes") or []) if m.get("stock_id") and m["end"] > start and m["start"] < end}
            history = set(meta.get("replaced_stock_ids") or [])
            skip = range_ids | history   # never go back to a clip that was already replaced
            best_path, best_score, best_sid = None, -1.0, None
            pool_reset = False
            for attempt in range(5):
                cand = generate_segment_clip(
                    search_text, duration, work_dir, index=scene_index or 0,
                    ai_video_enabled=ai_enabled and attempt == 0, skip_ids=skip, ai_text=prompt,
                )
                cand_path = str(work_dir / f"cand_{attempt}.mp4")
                sid = getattr(cand, "stock_id", None)
                cand.write_videofile(cand_path, fps=24, codec="libx264", audio=False, threads=os.cpu_count() or 2, logger=None)
                cand.close()
                if sid:
                    skip.add(sid)
                elif not ai_enabled and history and not pool_reset:
                    # Every matching clip was already used: allow older ones again.
                    pool_reset = True
                    skip = set(range_ids)
                    continue
                try:
                    score = clip_checks.novelty(graded_path, start, end, cand_path)
                except Exception:
                    score = 1.0
                if score > best_score:
                    best_path, best_score, best_sid = cand_path, score, sid
                if score >= NOVELTY_MIN or not sid:   # different enough, or nothing else to try (AI / colour)
                    break
            shutil.copy(best_path, new_silent_path)
            novelty_score, new_stock_id = best_score, best_sid
        else:
            new_clip.write_videofile(
                new_silent_path, fps=24, codec="libx264", audio=False,
                threads=os.cpu_count() or 2, logger=None,
            )
            new_clip.close()

        new_graded_path = str(work_dir / "new_segment_graded.mp4")
        segment_filter = build_visual_filter(
            meta.get("platform", "youtube"), meta.get("brightness", 0.0),
            meta.get("contrast", 1.0), meta.get("saturation", 1.0), meta.get("zoom", True),
        )
        subprocess.run(
            [FFMPEG, "-y", "-i", new_silent_path, "-vf", segment_filter,
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", new_graded_path],
            check=True, capture_output=True,
        )
        # Colour-match the new segment to the footage on either side of it
        # (best-effort — a failure here just keeps the unmatched segment).
        try:
            seam_filter = clip_checks.seam_color_filter(graded_path, new_graded_path, start, end, total_duration)
            if seam_filter:
                matched_path = str(work_dir / "new_segment_matched.mp4")
                subprocess.run(
                    [FFMPEG, "-y", "-i", new_graded_path, "-vf", seam_filter,
                     "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", matched_path],
                    check=True, capture_output=True,
                )
                new_graded_path = matched_path
        except Exception:
            pass

        # Re-encoded trims (not stream-copy) so the cut points land on the
        # exact requested second rather than snapping to the nearest
        # keyframe — these clips are short single scenes, so the extra
        # encode cost is negligible. Tried stream-copying these when the
        # edit lands on a scene boundary (cheaper, no generational quality
        # loss), but concatenating a copied slice of one encode session with
        # a freshly-encoded new segment produced decode glitches right at
        # the seam — a real production test caught it (a frame sampled just
        # inside the "untouched" side still showed stale content). Re-
        # encoding every piece through one consistent pass, as here, is what
        # was actually verified correct end-to-end.
        parts = []
        if start > 0:
            before_path = str(work_dir / "before.mp4")
            subprocess.run(
                [FFMPEG, "-y", "-i", graded_path, "-t", f"{start:.3f}", "-an",
                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", before_path],
                check=True, capture_output=True,
            )
            parts.append(before_path)
        parts.append(new_graded_path)
        if end < total_duration:
            after_path = str(work_dir / "after.mp4")
            subprocess.run(
                [FFMPEG, "-y", "-ss", f"{end:.3f}", "-i", graded_path, "-an",
                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", after_path],
                check=True, capture_output=True,
            )
            parts.append(after_path)

        concat_list = work_dir / "concat.txt"
        concat_list.write_text("\n".join(f"file '{Path(p).resolve()}'" for p in parts))
        new_raw_video = str(work_dir / "new_raw_video.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", new_raw_video],
            check=True, capture_output=True,
        )

        # Re-mux the ORIGINAL (untouched) audio track back over the whole
        # timeline — the voiceover/captions never change, only the picture.
        # "-c:a copy" (not a re-encode): graded_path's audio is already a
        # finished AAC stream from assemble_video's own encode, so passing
        # it through unchanged avoids a second lossy generation of audio
        # that never actually changed — confirmed via a real regeneration
        # run where the audio stream came out byte-identical only once this
        # used copy instead of re-encoding.
        # No "-shortest": re-encoded video can come out a frame or two shorter
        # than the audio, and trimming the audio to match made the audio differ
        # from the original (a real second-regeneration failure).
        new_graded_full = str(work_dir / "new_graded_full.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-i", new_raw_video, "-i", graded_path,
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "copy", new_graded_full],
            check=True, capture_output=True,
        )

        # Prove the "everything else stays the same" promise before saving:
        # identical audio, same length, untouched regions still match.
        checks = clip_checks.verify_regeneration(graded_path, new_graded_full, start, end)
        if not checks["passed"]:
            raise RuntimeError(f"Consistency check failed, original video left unchanged: {checks}")

        ass_path = str(work_dir / "captions.ass")
        Path(ass_path).write_text(build_caption_ass(
            meta.get("captions_srt", ""), meta.get("caption_style", "bold"), meta.get("caption_position", "bottom"),
            meta.get("caption_font"), meta.get("caption_font_size"), meta.get("caption_y"), platform=meta.get("platform"),
        ))
        new_final_path = str(work_dir / "new_final.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-i", new_graded_full, "-vf", build_ass_filter(ass_path),
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-c:a", "copy", new_final_path],
            check=True, capture_output=True,
        )

        probe = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", new_final_path],
            capture_output=True, text=True,
        )
        if probe.returncode != 0 or not probe.stdout.strip():
            reason = probe.stderr.strip() or "ffprobe reported no duration"
            if self.request.retries < self.max_retries:
                raise self.retry(countdown=3, exc=RuntimeError(f"Scene regeneration produced an invalid file: {reason}"))
            raise RuntimeError(f"Scene regeneration produced an invalid file after retry: {reason}")

        storage.ensure_bucket()
        version_dir = f"video/{job.project_id}/{job.id}/{uuid.uuid4().hex[:8]}"
        new_key = f"{version_dir}/final.mp4"
        storage_url = storage.upload_file(new_final_path, new_key, content_type="video/mp4")
        try:
            storage.upload_file(new_graded_full, f"{version_dir}/graded.mp4", content_type="video/mp4")
        except Exception:
            pass

        scenes_meta = list(meta.get("scenes") or [])
        if scene_index is not None and 0 <= scene_index < len(scenes_meta):
            scenes_meta[scene_index] = {**scenes_meta[scene_index], "text": prompt}
        meta["scenes"] = scenes_meta
        meta["replaced_stock_ids"] = sorted((set(meta.get("replaced_stock_ids") or []) | {m["stock_id"] for m in scenes_meta if m.get("stock_id") and m["end"] > start and m["start"] < end}))
        for m in scenes_meta:  # remember which clip now fills the range, so the next regeneration skips it too
            if m.get("end", 0) > start and m.get("start", 0) < end:
                m["stock_id"] = new_stock_id
        meta["version_note"] = (
            f"Replaced {start:.1f}s–{end:.1f}s with {'your own clip' if replacement_key else 'new footage'}"
            + ("" if replacement_key else f": “{prompt[:80]}”")
        )
        meta["last_regenerated_range"] = {"start": start, "end": end, "prompt": prompt, "checks": checks, "novelty": novelty_score, "source": "upload" if replacement_key else "generated"}
        new_artifact = save_artifact(db, job, "assembly", ArtifactType.video, storage_url, metadata=meta, platform=artifact.platform)
        # Same reasoning as recaption_video: save_artifact's stage="assembly"
        # branch resets job.status to "running" — restore "done" since this
        # is a correction to an already-finished job, not a fresh render.
        job.current_stage = PipelineStage.done
        job.status = PipelineStatus.complete
        db.commit()
        return {"status": "complete", "storage_url": storage_url, "artifact_id": str(new_artifact.id), "checks": checks}

    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffmpeg failed: {e.stderr.decode(errors='ignore')}") from e
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.publish_video", bind=True)
def publish_video(self, publish_job_id: str):
    """Uploads a finished video artifact to YouTube or Facebook. Runs on a
    Celery worker for the same reason video assembly does — a video upload
    over the account's actual connection speed is not something to hold a
    request handler open for.
    """
    db = SessionLocal()
    work_dir = Path(f"/tmp/publish_jobs/{publish_job_id}")
    try:
        job = db.query(PublishJob).filter(PublishJob.id == publish_job_id).first()
        if job is None:
            raise ValueError(f"PublishJob {publish_job_id} not found")
        if job.status == PublishStatus.canceled:
            return {"status": "canceled"}

        # Claim the job atomically: a second delivery of the same task (a
        # Redis redelivery, a double click) finds it already uploading or
        # published and does nothing, instead of uploading the video twice.
        claimed = (
            db.query(PublishJob)
            .filter(
                PublishJob.id == publish_job_id,
                PublishJob.status.in_([PublishStatus.pending, PublishStatus.scheduled, PublishStatus.failed]),
            )
            .update({"status": PublishStatus.uploading}, synchronize_session=False)
        )
        db.commit()
        if not claimed:
            db.refresh(job)
            return {"status": job.status.value, "skipped": "already handled by another delivery"}
        db.refresh(job)

        artifact = db.query(Artifact).filter(Artifact.id == job.artifact_id).first()
        account = db.query(Account).filter(Account.id == job.account_id).first()
        if artifact is None or account is None:
            raise ValueError("Artifact or Account for this publish job no longer exists")

        work_dir.mkdir(parents=True, exist_ok=True)
        source_path = str(work_dir / "source.mp4")
        storage.download_to_path(storage.key_from_storage_url(artifact.storage_url), source_path)

        if job.watermark:
            watermarked_path = str(work_dir / "watermarked.mp4")
            # A Brand Kit's real logo image takes priority over the plain
            # text watermark — same on/off toggle (job.watermark), just a
            # nicer result when the project has a kit attached.
            project = db.query(Project).filter(Project.id == job.project_id).first()
            brand_kit = (
                db.query(BrandKit).filter(BrandKit.id == project.brand_kit_id).first()
                if project and project.brand_kit_id else None
            )
            if brand_kit and brand_kit.watermark_url:
                logo_path = str(work_dir / "watermark_logo.png")
                storage.download_to_path(storage.key_from_storage_url(brand_kit.watermark_url), logo_path)
                subprocess.run(
                    [FFMPEG, "-y", "-i", source_path, "-i", logo_path,
                     "-filter_complex", build_watermark_image_filter_complex(brand_kit.watermark_position),
                     "-map", "[outv]", "-map", "0:a",
                     "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", watermarked_path],
                    check=True, capture_output=True,
                )
            else:
                subprocess.run(
                    [FFMPEG, "-y", "-i", source_path, "-vf", build_watermark_filter(),
                     "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", watermarked_path],
                    check=True, capture_output=True,
                )
            upload_path = watermarked_path
        else:
            upload_path = source_path

        title = job.title or "Untitled"
        description = job.description or ""

        # Synthetic-media disclosure: an AI presenter or AI-generated scenes
        # make this "altered or synthetic content" under YouTube's and
        # Meta's policies, so tag it automatically rather than relying on the
        # user to remember. YouTube gets the API flag; both platforms get a
        # plain-language line in the description.
        art_meta = artifact.metadata_json or {}
        synthetic = bool(art_meta.get("presenter_style") or art_meta.get("ai_video_scenes"))
        if synthetic and "ai-generated" not in description.lower():
            description = (description + "\n\n" if description else "") + "Contains AI-generated visuals."

        if job.platform == "youtube":
            access_token = asyncio.run(get_valid_google_access_token(db, account))
            result = upload_video(access_token, upload_path, title, description, privacy_status=job.privacy or "unlisted", contains_synthetic_media=synthetic)
        elif job.platform == "facebook":
            # A Reel has no separate title field: the title is the caption's first line (it used to be dropped, so a Reel
            # published without a description had no caption at all).
            caption = description if title.strip().lower() in description.lower() else f"{title}\n\n{description}".strip()
            result = asyncio.run(upload_reel(account.external_page_id, account.access_token, upload_path, caption))
        else:
            raise ValueError(f"Unsupported publish platform: {job.platform}")

        job.status = PublishStatus.published
        job.external_video_id = result["video_id"]
        job.external_url = result["url"]
        job.published_at = datetime.now(timezone.utc)

        # Attach the project's latest generated thumbnail, if any — this is
        # what previously left "Generate Thumbnail" purely decorative, since
        # nothing here ever looked the artifact up or sent it anywhere.
        # YouTube-only: Facebook's Graph API has no equivalent "set a custom
        # cover image" call for Reels uploaded through video_reels.
        if job.platform == "youtube":
            from app.services.artifacts import chosen_thumbnail
            thumbnail_artifact = chosen_thumbnail(db, job.project_id, job.platform)
            if thumbnail_artifact is not None:
                try:
                    image_bytes = storage.download_bytes(storage.key_from_storage_url(thumbnail_artifact.storage_url))
                    set_thumbnail(access_token, result["video_id"], image_bytes)
                except Exception as thumb_err:
                    # The video itself published fine — a thumbnail-attach
                    # failure (commonly: channel not phone-verified, or the
                    # account needs to reconnect for the newer force-ssl
                    # scope) shouldn't be reported as a failed publish.
                    job.error_message = explain_thumbnail_error(thumb_err)

        db.commit()
        return {"status": "published", "url": result["url"]}

    except Exception as e:
        db.rollback()
        job = db.query(PublishJob).filter(PublishJob.id == publish_job_id).first()
        if job:
            job.status = PublishStatus.failed
            job.error_message = str(e)[:2000]
            if _is_auth_error(job.platform, e):
                account = db.query(Account).filter(Account.id == job.account_id).first()
                if account:
                    account.needs_reauth = True
            db.commit()
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        db.close()


@celery_app.task(name="app.tasks.poll_all_published_videos")
def poll_all_published_videos():
    """Celery Beat hourly job (Phase 5) — pulls fresh view/engagement stats
    for every published video and appends a VideoMetrics snapshot, so the
    analytics dashboard can chart trends over time rather than a single
    current number. One video's API failure (revoked token, deleted video)
    doesn't stop the rest of the batch.
    """
    from app.models import VideoMetrics

    db = SessionLocal()
    polled, failed = 0, 0
    try:
        jobs = db.query(PublishJob).filter(PublishJob.status == PublishStatus.published).all()
        for job in jobs:
            try:
                account = db.query(Account).filter(Account.id == job.account_id).first()
                if account is None or not job.external_video_id:
                    continue

                if job.platform == "youtube":
                    access_token = asyncio.run(get_valid_google_access_token(db, account))
                    stats = asyncio.run(pull_youtube_stats(access_token, job.external_video_id))
                elif job.platform == "facebook":
                    stats = asyncio.run(pull_facebook_stats(job.external_video_id, account.access_token))
                else:
                    continue

                db.add(VideoMetrics(
                    publish_job_id=job.id,
                    views=stats.get("views"), likes=stats.get("likes"),
                    comments=stats.get("comments"), shares=stats.get("shares"),
                    watch_time_seconds=stats.get("watch_time_seconds"),
                ))
                db.commit()
                polled += 1
            except Exception as e:  # noqa: BLE001
                db.rollback()
                failed += 1
                # Said out loud: a dead token used to make every video silently show "no numbers" for days.
                log.warning("stats poll failed for publish job %s (%s): %s", job.id, job.platform, str(e)[:200])
        return {"polled": polled, "failed": failed}
    finally:
        db.close()


ANALYSIS_MAX_PER_RUN = 3        # the language-model quota is shared and limited, so only a few videos per run
ANALYSIS_WINDOW_DAYS = 30       # videos older than this are no longer monitored


@celery_app.task(name="app.tasks.analyze_published_videos")
def analyze_published_videos():
    """Celery Beat job: for recently published YouTube videos and Facebook Reels that have gathered enough new comments, read the comments,
    compare the video with the creator's earlier ones, and store an audience analysis (sentiment, themes, questions,
    suggestions). A video is skipped until at least a few new comments have arrived and several hours have passed since its
    last analysis (insights.needs_analysis), and only a few videos are analysed per run to protect the model quota."""
    from datetime import timedelta

    from app.services import insights as insights_service
    from app.services.video_history import _latest_metrics, analyze_video, latest_insights

    db = SessionLocal()
    analysed, failed = 0, 0
    try:
        since = datetime.now(timezone.utc) - timedelta(days=ANALYSIS_WINDOW_DAYS)
        jobs = (
            db.query(PublishJob)
            .filter(PublishJob.status == PublishStatus.published, PublishJob.platform.in_(("youtube", "facebook")), PublishJob.published_at >= since)
            .order_by(PublishJob.published_at.desc())
            .all()
        )
        ids = [j.id for j in jobs]
        metrics, latest = _latest_metrics(db, ids), latest_insights(db, ids)
        for job in jobs:
            if analysed >= ANALYSIS_MAX_PER_RUN:
                break
            m, last = metrics.get(job.id), latest.get(job.id)
            last_info = {"analyzed_at": last.analyzed_at, "comments_total": last.comments_total} if last else None
            if not insights_service.needs_analysis(m.comments if m else None, last_info):
                continue
            try:
                project = db.query(Project).filter(Project.id == job.project_id).first()
                user = db.query(User).filter(User.id == project.user_id).first() if project else None
                if user is None:
                    continue
                asyncio.run(analyze_video(db, user, job))
                analysed += 1
            except Exception:
                db.rollback()
                failed += 1
        return {"analysed": analysed, "failed": failed}
    finally:
        db.close()
