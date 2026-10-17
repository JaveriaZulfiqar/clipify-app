"""LangGraph pipeline API (requirements Module 8): start a run, review each stage, approve / revise / go back / stop, resume any time.

POST /graph/start    run the script stage and pause for review                      -> {thread_id, status, stage, output, actions}
POST /graph/resume   {thread_id, action: approve|revise|goto|stop, feedback?, settings?, script_text?, goto_stage?}
GET  /graph/{thread_id}   current state without changing it
State is checkpointed after every step in Postgres (in memory if the Postgres checkpointer is unavailable; every response says which, so a restart
losing runs is never a surprise). A run belongs to the user who started it.
"""
import asyncio
import logging
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import DATABASE_URL, get_db
from app.dependencies import get_current_user
from app.models import PipelineJob, User
from app.services import pipeline_graph as pg, rate_limit
from app.services.llm_errors import groq_wait_minutes
from app.services.artifacts import get_owned_project
from app.services.graph_runners import ProductionRunners

router = APIRouter()
log = logging.getLogger("uvicorn.error")
_graph = None
_kind = "memory"


def get_graph():
    """Built once per process: the graph with Postgres checkpoints, or in-memory ones if that is unavailable."""
    global _graph, _kind
    if _graph is None:
        saver = None
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            uri = DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://")
            pool = ConnectionPool(uri, max_size=4, open=True, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
            saver = PostgresSaver(pool)
            saver.setup()
            _kind = "postgres"
        except Exception as e:  # noqa: BLE001
            log.warning("LangGraph: Postgres checkpointer unavailable (%s); using in-memory checkpoints (runs are lost on restart)", str(e)[:120])
            from langgraph.checkpoint.memory import InMemorySaver
            saver, _kind = InMemorySaver(), "memory"
        _graph = pg.build_graph(ProductionRunners(), saver)
    return _graph


class StartRequest(BaseModel):
    project_id: str
    topic: str
    platform: str = "youtube"
    style: str = "storytelling"
    tone: str = "casual"
    language: str = "English"
    language_code: str = "en"
    duration: str = "60"
    reference_ids: list[str] = []
    style_strength: str = "balanced"
    hook_index: int | None = 0
    speed: str = "1"
    gender: str = "female"
    pitch: str = "normal"
    bg_music: bool = False
    music_style: str = "ambient"
    music_volume: int = 30
    caption_style: str = "bold"
    caption_position: str = "bottom"
    ai_video_scenes: bool = False
    presenter_style: str | None = None


class ResumeRequest(BaseModel):
    thread_id: str
    action: str
    feedback: str = ""
    settings: dict | None = None
    script_text: str | None = None
    goto_stage: str | None = None


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _owned_state(graph, thread_id: str, user: User) -> dict:
    values = graph.get_state(_config(thread_id)).values or {}
    if not values or values.get("user_id") != str(user.id):
        raise HTTPException(status_code=404, detail="Pipeline run not found")
    return values


async def _invoke(graph, payload, thread_id: str) -> dict:
    try:
        return await asyncio.to_thread(graph.invoke, payload, _config(thread_id))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        wait = groq_wait_minutes(str(e))
        if wait is not None:
            raise HTTPException(status_code=429, detail=f"The free AI quota for today is used up. This step will work again in about {wait} minutes.", headers={"Retry-After": str(wait * 60)})
        log.exception("graph run failed")
        raise HTTPException(status_code=500, detail=f"Pipeline step failed: {str(e)[:300]}")


@router.post("/start", dependencies=[Depends(rate_limit.limit("graph", 30, 60))])
async def start(data: StartRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        project = get_owned_project(db, uuid.UUID(data.project_id), user)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project_id")
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if not data.topic.strip():
        raise HTTPException(status_code=400, detail="Topic cannot be empty")
    graph = get_graph()
    thread_id = f"{data.project_id}:{uuid.uuid4().hex[:8]}"
    settings = data.model_dump(exclude={"project_id"})
    result = await _invoke(graph, pg.initial_state(str(user.id), data.project_id, settings), thread_id)
    return {"thread_id": thread_id, "checkpointer": _kind, **pg.summarise(result, graph, _config(thread_id))}


@router.post("/resume", dependencies=[Depends(rate_limit.limit("graph", 30, 60))])
async def resume(data: ResumeRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    graph = get_graph()
    values = _owned_state(graph, data.thread_id, user)
    if data.action not in pg.ACTIONS:
        raise HTTPException(status_code=400, detail=f"action must be one of {pg.ACTIONS}")
    snap = graph.get_state(_config(data.thread_id))
    if not snap.next:
        raise HTTPException(status_code=409, detail=f"This run has already {values.get('status', 'finished')}")
    if data.action == "approve" and values.get("stage") == "assembly":
        job_id = (values.get("outputs", {}).get("assembly") or {}).get("job_id")
        job = db.query(PipelineJob).filter(PipelineJob.id == uuid.UUID(job_id)).first() if job_id else None
        if job is None or job.status.value != "complete":
            raise HTTPException(status_code=409, detail="The video is still rendering (or failed); approve when it is complete")
    decision = {"action": data.action, "feedback": data.feedback, "settings": data.settings, "script_text": data.script_text, "goto_stage": data.goto_stage}
    result = await _invoke(graph, Command(resume=decision), data.thread_id)
    return {"thread_id": data.thread_id, "checkpointer": _kind, **pg.summarise(result, graph, _config(data.thread_id))}


@router.get("/{thread_id}")
def state(thread_id: str, user: User = Depends(get_current_user)):
    graph = get_graph()
    values = _owned_state(graph, thread_id, user)
    snap = graph.get_state(_config(thread_id))
    pending = None
    for t in snap.tasks:
        if t.interrupts:
            pending = t.interrupts[0].value
    return {"thread_id": thread_id, "checkpointer": _kind, "status": "awaiting_review" if snap.next else values.get("status", "complete"),
            "stage": values.get("stage"), "history": values.get("history", []), "pending": pending, "outputs": values.get("outputs", {})}
