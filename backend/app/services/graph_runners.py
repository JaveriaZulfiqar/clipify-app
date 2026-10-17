"""The three stages of the LangGraph pipeline, as thin adapters over the code the app already has (nothing is re-implemented here).

script    -> routers.script.generate_script   (safety gate, consistency checks, hook rules, artifact saved)
voice     -> routers.voice.generate_voice     (voice settings, music, artifact saved)
assembly  -> routers.video.assemble           (queues the Celery render; the person watches the usual status, then approves)
Each runs in a worker thread (the graph is invoked with asyncio.to_thread), so async endpoint code is driven with asyncio.run.
"""
import asyncio
import os
import uuid

from app.database import SessionLocal
from app.models import User


class ProductionRunners:
    def script(self, state: dict) -> dict:
        from app.routers import script as sr

        s, fb = state["settings"], (state["feedback"].get("script") or "").strip()
        override = (state.get("overrides") or {}).get("script_text")
        previous = (state.get("previous") or {}).get("script") or {}
        if override:                                    # the person edited the text: use it as-is, keep the hooks
            words = len(override.split())
            return {"script": override, "hooks": previous.get("hooks", []), "word_count": words, "estimated_duration": sr.estimate_duration_label(words),
                    "safety_notice": "", "fact_check": [], "edited_by_user": True}
        req = sr.ScriptRequest(
            topic=s["topic"], platform=s.get("platform", "youtube"), style=s.get("style", "storytelling"), tone=s.get("tone", "casual"),
            language=s.get("language", "English"), duration=str(s.get("duration", "60")), user_prompt=fb,
            current_script=previous.get("script", "") if fb else "", project_id=state["project_id"],
            reference_ids=s.get("reference_ids", []), style_strength=s.get("style_strength", "balanced"),
        )

        async def go():
            with SessionLocal() as db:
                user = db.get(User, uuid.UUID(state["user_id"]))
                return await sr.generate_script(req, db, user)
        r = asyncio.run(go())
        return {"script": r.script, "hooks": r.hooks, "word_count": r.word_count, "estimated_duration": r.estimated_duration,
                "safety_notice": r.safety_notice, "fact_check": r.fact_check}

    def voice(self, state: dict) -> dict:
        from app.routers import voice as vr

        s, script = state["settings"], state["outputs"]["script"]
        text = script["script"]
        idx = s.get("hook_index")
        if isinstance(idx, int) and 0 <= idx < len(script.get("hooks", [])):
            text = script["hooks"][idx].rstrip() + " " + text          # the chosen hook goes first, as on the Script page
        req = vr.VoiceRequest(
            script=text, tone=s.get("tone", "casual"), speed=str(s.get("speed", "1")), gender=s.get("gender", "female"), pitch=s.get("pitch", "normal"),
            bg_music=bool(s.get("bg_music", False)), music_style=s.get("music_style", "ambient"), music_volume=int(s.get("music_volume", 30)),
            project_id=state["project_id"], platform=s.get("platform", "youtube"), language=s.get("language_code", "en"),
        )

        async def go():
            with SessionLocal() as db:
                user = db.get(User, uuid.UUID(state["user_id"]))
                resp = await vr.generate_voice(req, db, user)
                size = os.path.getsize(resp.path)
                url = resp.headers.get("X-Artifact-Storage-Url")
                if resp.background is not None:
                    await resp.background()                              # remove the scratch folder: the audio is in object storage
                return size, url
        size, url = asyncio.run(go())
        return {"audio_bytes": size, "storage_url": url, "words": len(text.split())}

    def assembly(self, state: dict) -> dict:
        from app.routers import video as vd

        s = state["settings"]
        req = vd.VideoAssembleRequest(
            project_id=state["project_id"], caption_style=s.get("caption_style", "bold"), caption_position=s.get("caption_position", "bottom"),
            platform=s.get("platform"), ai_video_scenes=bool(s.get("ai_video_scenes", False)), presenter_style=s.get("presenter_style"),
            brightness=float(s.get("brightness", 0.0)), contrast=float(s.get("contrast", 1.0)), saturation=float(s.get("saturation", 1.0)),
        )
        with SessionLocal() as db:
            user = db.get(User, uuid.UUID(state["user_id"]))
            r = vd.assemble(req, db, user)
        return {"job_id": r.job_id, "task_id": r.task_id, "status": r.status}
