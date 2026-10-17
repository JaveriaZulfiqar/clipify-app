"""Live pipeline status — a WebSocket per job, fed by app/services/ws_events.py's
Redis pub/sub publishes from the Celery worker. Purely additive: the frontend
keeps its existing polling loop as the source of truth for "is it done yet",
this only supplies a nicer "what's happening right now" string while it waits.
"""
import asyncio
import os
import uuid

import redis.asyncio as redis_asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from fastapi.exceptions import HTTPException

from app.database import SessionLocal
from app.dependencies import get_user_from_token
from app.services.artifacts import get_owned_job

router = APIRouter()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


async def _forward(pubsub: "redis_asyncio.client.PubSub", websocket: WebSocket) -> None:
    async for message in pubsub.listen():
        if message["type"] == "message":
            await websocket.send_text(message["data"])


@router.websocket("/pipeline/{job_id}")
async def pipeline_status_ws(websocket: WebSocket, job_id: uuid.UUID, token: str = Query(...)):
    # Ownership check happens before accept() — a browser WebSocket can't set
    # an Authorization header, so the token travels as a query param and is
    # validated with the same get_user_from_token() every HTTP route uses.
    db = SessionLocal()
    try:
        user = get_user_from_token(token, db)
        get_owned_job(db, job_id, user)
    except HTTPException:
        await websocket.close(code=4401)
        return
    finally:
        db.close()

    await websocket.accept()
    redis = redis_asyncio.from_url(REDIS_URL, decode_responses=True)
    pubsub = redis.pubsub()
    channel = f"pipeline:{job_id}"
    await pubsub.subscribe(channel)

    forward_task = asyncio.create_task(_forward(pubsub, websocket))
    try:
        # Nothing meaningful ever arrives from the client — this just blocks
        # until the socket closes, so disconnect is detected promptly instead
        # of leaking the forward_task and Redis subscription indefinitely.
        await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        forward_task.cancel()
        await pubsub.unsubscribe(channel)
        await pubsub.close()
        await redis.close()
