"""Live check of cross-fade transitions on the real stack, WITHOUT spending language-model quota (the voice comes from a fixed script):
renders the same project twice (hard cuts, then cross-fade) and compares time, length and A/V sync. Run inside the app container:
    docker compose exec -T -e PYTHONPATH=/app -w /app app python3 -u scripts/live_crossfade.py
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


def render(transition):
    t0 = time.time()
    r = c.post("/video/assemble", json={"project_id": pid, "caption_style": "bold", "transition": transition})
    job = r.json()["job_id"]
    seen = False
    while time.time() - t0 < 900:
        st = c.get(f"/video/{job}/status").json()
        seen = seen or st["status"] == "running" or st["current_stage"] not in ("done",)
        q = (c.get(f"/video/scenes?project_id={pid}").json() or {}).get("quality") or {}
        if q.get("transition") == transition and st["status"] in ("complete", "failed"):
            return time.time() - t0, q, st["status"]
        time.sleep(8)
    return time.time() - t0, {}, "timeout"


try:
    pid = c.post("/projects", json={"title": "Crossfade live", "platform": "youtube"}).json()["id"]
    rv = c.post("/voice/generate", json={"script": TEXT, "tone": "casual", "gender": "female", "project_id": pid})
    check("voice from a fixed script (no language-model call)", rv.status_code == 200 and len(rv.content) > 20000, f"{rv.status_code} {len(rv.content)} bytes")
    t_cut, q_cut, s_cut = render("none")
    check("hard-cut render", s_cut == "complete" and (q_cut.get("validation") or {}).get("passed"), f"{t_cut:.0f}s gap={q_cut.get('length_gap_s')} scenes={q_cut.get('stock_scenes')}+{q_cut.get('fallback_scenes')} fallback")
    t_xf, q_xf, s_xf = render("crossfade")
    v = q_xf.get("validation") or {}
    check("cross-fade render passes the file validation", s_xf == "complete" and v.get("passed") and q_xf.get("transition") == "crossfade", f"{t_xf:.0f}s problems={v.get('problems')}")
    check("cross-fade keeps the video in step with the voice", (q_xf.get("length_gap_s") or 9) < 1.0 and (v.get("checks") or {}).get("av_drift_s", 9) < 0.3, f"gap={q_xf.get('length_gap_s')} drift={(v.get('checks') or {}).get('av_drift_s')}")
    print(f"TIMING hard-cut {t_cut:.0f}s | cross-fade {t_xf:.0f}s | extra {t_xf - t_cut:+.0f}s ({100 * (t_xf - t_cut) / max(t_cut, 1):+.0f} %)", flush=True)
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
