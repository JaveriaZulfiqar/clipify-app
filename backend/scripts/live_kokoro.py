"""Live check of the optional Kokoro voice engine on the real stack, WITHOUT spending language-model quota: voice with Kokoro, then a full
render on that voice (Whisper timings, scenes, captions, validator). Run inside the app container:
    docker compose exec -T -e PYTHONPATH=/app -w /app app python3 -u scripts/live_kokoro.py
Creates a throw-away user and removes it at the end."""
import time
import uuid

import httpx
from sqlalchemy import text

from app.auth_utils import create_access_token
from app.database import SessionLocal
from app.models import User

TEXT = ("Octopuses have three hearts, and two of them stop when they swim. That is why they prefer to crawl. "
        "Their blood is blue, because it carries copper instead of iron. And each arm has its own tiny brain, so an arm can taste and decide on its own. "
        "Strange, clever and a little alien: that is the octopus.")
db = SessionLocal()
sub = "smoke-" + uuid.uuid4().hex[:8]
user = User(google_sub=sub, email=f"{sub}@example.com", name="Fade")
db.add(user); db.commit()
c = httpx.Client(base_url="http://localhost:8000", timeout=900, headers={"Authorization": "Bearer " + create_access_token({"sub": sub, "email": user.email, "name": "Fade"})})
results = []


def check(name, passed, detail=""):
    results.append(bool(passed)); print(("OK   " if passed else "FAIL ") + name, str(detail)[:260], flush=True)


def render():
    t0 = time.time()
    job = c.post("/video/assemble", json={"project_id": pid, "caption_style": "bold"}).json()["job_id"]
    while time.time() - t0 < 900:
        st = c.get(f"/video/{job}/status").json()
        if st["status"] in ("complete", "failed"):
            return time.time() - t0, (c.get(f"/video/scenes?project_id={pid}").json() or {}).get("quality") or {}, st["status"]
        time.sleep(8)
    return time.time() - t0, {}, "timeout"


def voice_meta():
    row = db.execute(text("select metadata_json from artifacts where job_id in (select id from pipeline_jobs where project_id=:p) and type='voice' order by created_at desc limit 1"), {"p": pid}).fetchone()
    return (row[0] if row else {}) or {}


try:
    pid = c.post("/projects", json={"title": "Kokoro live", "platform": "youtube"}).json()["id"]
    t0 = time.time()
    rv = c.post("/voice/generate", json={"script": TEXT, "tone": "casual", "gender": "female", "engine": "kokoro", "project_id": pid})
    took = time.time() - t0
    check("kokoro voice generated", rv.status_code == 200 and len(rv.content) > 20000, f"{rv.status_code} {len(rv.content)} bytes in {took:.0f}s")
    m = voice_meta()
    check("metadata says kokoro really spoke", m.get("engine") == "kokoro" and m.get("voice") == "af_heart", f"engine={m.get('engine')} voice={m.get('voice')} seconds={m.get('seconds')} pace_warning={m.get('pace_warning')}")
    t0 = time.time()
    rm = c.post("/voice/generate", json={"script": TEXT, "tone": "casual", "gender": "male", "engine": "kokoro", "project_id": pid})
    mm = voice_meta()
    check("male voice stays on Edge (not covered by the test)", rm.status_code == 200 and mm.get("engine") == "edge", f"engine={mm.get('engine')}")
    rv = c.post("/voice/generate", json={"script": TEXT, "tone": "casual", "gender": "female", "engine": "kokoro", "project_id": pid})
    t_r, q, st = render()
    v = q.get("validation") or {}
    check("full render on the Kokoro voice passes validation", st == "complete" and v.get("passed"), f"{t_r:.0f}s problems={v.get('problems')} gap={q.get('length_gap_s')} caption_match={q.get('caption_match')}")
    check("video stays in step with the voice", (q.get("length_gap_s") or 9) < 1.0 and (v.get("checks") or {}).get("av_drift_s", 9) < 0.3, f"drift={(v.get('checks') or {}).get('av_drift_s')}")
finally:
    try:
        db.rollback()
        for (p,) in db.execute(text("select id from projects where user_id=:u"), {"u": user.id}).fetchall():
            db.execute(text("delete from project_shares where project_id=:p"), {"p": p}); db.execute(text("delete from publish_jobs where project_id=:p"), {"p": p})
            for (j,) in db.execute(text("select id from pipeline_jobs where project_id=:p"), {"p": p}).fetchall():
                db.execute(text("delete from artifacts where job_id=:j"), {"j": j})
            db.execute(text("delete from pipeline_jobs where project_id=:p"), {"p": p}); db.execute(text("delete from projects where id=:p"), {"p": p})
        db.execute(text("delete from users where id=:u"), {"u": user.id}); db.commit(); print("cleanup done", flush=True)
    except Exception as e:  # noqa: BLE001
        db.rollback(); print("cleanup failed:", str(e)[:200])
print("SUMMARY:", sum(results), "passed,", len(results) - sum(results), "failed")
