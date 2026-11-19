"""Liveness and a deeper dependency check. No login: a monitor has to be able to call it. It returns no secrets."""
import asyncio

from fastapi import APIRouter, Response

from app.services import health

router = APIRouter()


@router.get("")
def alive():
    return {"status": "ok"}


@router.get("/deep")
async def deep(response: Response):
    """Runs every check (a few seconds at most). The HTTP status is 200 for ok or degraded and 503 for down, so a plain
    `curl --fail` in a cron job is enough to notice an outage."""
    result = await asyncio.to_thread(health.run_all)
    if result["status"] == "down":
        response.status_code = 503
    return result
