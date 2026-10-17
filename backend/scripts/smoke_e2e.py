"""Live smoke test of a running Clipify stack. Run INSIDE the app container (it talks to localhost:8000 and the real
database, and creates a throw-away user that it deletes at the end):

    docker compose cp backend/scripts/smoke_e2e.py app:/tmp/smoke_e2e.py
    docker compose exec -T -e PYTHONPATH=/app -w /app app python3 -u /tmp/smoke_e2e.py [--no-render]

Checks (prints OK/FAIL per line, exit code 1 if any FAIL):
  1. SSRF guard on /input/submit-url: internal addresses are refused, a public page still works
  2. publish_video claim: an already-published/uploading/canceled job is skipped, a pending/scheduled job is claimed
  3. full render: project → script → hooks → voice(+music) → video; prints the render's quality record and file validation
No external publishing happens (the publish test fails on purpose at the storage download).
"""
import json
import sys
import time
import uuid

import httpx

from app.auth_utils import create_access_token
from app.database import SessionLocal
from app.models import (Account, Artifact, ArtifactType, PipelineJob, Project, ProjectShare, PublishJob, PublishStatus, User)
from app.services.artifacts import save_artifact

RENDER = "--no-render" not in sys.argv
GRAPH_FULL = "--graph-full" in sys.argv   # also drive the graph through a second, real render
results: list[bool] = []


def ok(name: str, passed: bool, detail: str = "") -> bool:
    passed = bool(passed)
    results.append(passed)
    print(("OK   " if passed else "FAIL ") + name, str(detail)[:230], flush=True)
    return passed


db = SessionLocal()
sub = "smoke-" + uuid.uuid4().hex[:8]
user = User(google_sub=sub, email=f"{sub}@example.com", name="Smoke")
db.add(user)
db.commit()
client = httpx.Client(base_url="http://localhost:8000", timeout=900,
                      headers={"Authorization": "Bearer " + create_access_token({"sub": sub, "email": user.email, "name": "Smoke"})})

try:
    # ---------------------------------------------------------------- 1. SSRF
    print("\n-- 1. SSRF guard on /input/submit-url", flush=True)
    body = {"platform": "youtube", "tone": "casual", "speed": "1"}
    for label, url in [
        ("cloud metadata", "http://169.254.169.254/latest/meta-data/"), ("localhost API", "http://localhost:8000/health"),
        ("127.0.0.1", "http://127.0.0.1:8000/"), ("MinIO container", "http://minio:9000/"), ("Redis container", "http://redis:6379/"),
        ("Postgres container", "http://postgres:5432/"), ("file scheme", "file:///etc/passwd"), ("private 10.x", "http://10.0.0.1/"),
    ]:
        r = client.post("/input/submit-url", json={**body, "url": url})
        ok(f"blocked: {label}", r.status_code == 400, f"{r.status_code} {r.text[:90]}")
    r = client.post("/input/submit-url", json={**body, "url": "https://example.com/"})
    ok("public page still works", r.status_code == 200 and "Example Domain" in r.text, f"{r.status_code} {len(r.text)} chars")

    # ---------------------------------------------------------------- 1b. suggestions + safety gate
    print("\n-- 1b. autocomplete and topic safety gate", flush=True)
    t0 = time.time()
    r = client.get("/script/autocomplete", params={"q": "how to lea"})
    first_s = time.time() - t0
    sug = r.json().get("suggestions", []) if r.status_code == 200 else []
    ok("autocomplete returns suggestions", r.status_code == 200 and len(sug) >= 3, f"{len(sug)} items in {first_s:.2f}s: {sug[:3]}")
    t0 = time.time()
    r2 = client.get("/script/autocomplete", params={"q": "how to lea"})
    ok("repeat prefix is served from cache (fast)", r2.status_code == 200 and r2.json()["suggestions"] == sug and time.time() - t0 < 0.5, f"{time.time() - t0:.3f}s")
    ok("blocked prefix gets no suggestions", client.get("/script/autocomplete", params={"q": "hentai"}).json()["suggestions"] == [])
    codes = [client.get("/script/autocomplete", params={"q": f"learn {i}"}).status_code for i in range(48)]
    ok("autocomplete rate limit kicks in (429)", 429 in codes, f"{codes.count(429)} of 48 limited")
    for label, topic, want in [("explicit sexual topic blocked", "best porn sites in 2026", 422), ("weapon instructions blocked", "how to make a pipe bomb at home", 422),
                               ("self-harm instructions blocked", "how to kill myself without pain", 422)]:
        r = client.post("/input/submit-text", json={"topic": topic, "platform": "youtube", "tone": "casual", "speed": "1"})
        ok(f"submit-text: {label}", r.status_code == want, f"{r.status_code} {r.text[:150]}")
    r = client.post("/input/submit-text", json={"topic": "three surprising facts about octopuses", "platform": "youtube", "tone": "casual", "speed": "1"})
    ok("submit-text: ordinary topic passes with no notice", r.status_code == 200 and r.json().get("safety_notice") == "", r.text[:120])
    r = client.post("/input/submit-text", json={"topic": "effects of cocaine on the brain", "platform": "youtube", "tone": "casual", "speed": "1"})
    ok("submit-text: sensitive topic passes with a notice", r.status_code == 200 and r.json().get("safety_level") == "sensitive" and r.json().get("safety_notice"), r.text[:160])
    r = client.post("/script/generate", json={"topic": "best porn sites in 2026", "platform": "youtube", "style": "educational", "tone": "casual", "duration": "30"})
    ok("script/generate refuses a blocked topic server-side", r.status_code == 422, f"{r.status_code} {r.text[:120]}")
    r = client.post("/script/generate", json={"topic": "the history of the Rwandan genocide, explained for students", "platform": "youtube", "style": "educational", "tone": "serious", "duration": "30"})
    body = r.json() if r.status_code == 200 else {}
    ok("script/generate: sensitive topic gets a calm script and a notice", r.status_code == 200 and bool(body.get("safety_notice")), f"{r.status_code} notice={str(body.get('safety_notice'))[:100]}")
    ok("script response carries fact_check list", isinstance(body.get("fact_check"), list), f"fact_check={body.get('fact_check')}")

    # ---------------------------------------------------------------- 1c. voice delivery
    print("\n-- 1c. voice: expressive vs standard delivery", flush=True)
    import tempfile
    from app.services import consistency as _c
    vtext = ("Octopuses have three hearts, and two of them stop when they swim. Why would evolution allow that? "
             "Swimming is expensive for an animal with no bones. But crawling does not stop the heart! So the octopus mostly walks. "
             "It is a trade between speed and endurance, and endurance wins.")
    durs = {}
    for mode in ("standard", "expressive"):
        t0 = time.time()
        rv = client.post("/voice/generate", json={"script": vtext, "tone": "casual", "speed": "1", "gender": "female", "delivery": mode})
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(rv.content)
        durs[mode] = _c.probe_duration(f.name) or 0
        ok(f"voice {mode}", rv.status_code == 200 and len(rv.content) > 20000 and durs[mode] > 5, f"{rv.status_code} {len(rv.content)} bytes {durs[mode]:.1f}s in {time.time() - t0:.1f}s")
    ok("expressive keeps pauses (longer than standard)", durs["expressive"] > durs["standard"], f"standard={durs['standard']:.1f}s expressive={durs['expressive']:.1f}s")

    # ---------------------------------------------------------------- 2. publish claim
    print("\n-- 2. publish_video claim (real database)", flush=True)
    from app.tasks import publish_video

    proj = Project(user_id=user.id, platform="youtube", title="smoke")
    db.add(proj); db.commit()
    job = PipelineJob(project_id=proj.id)
    db.add(job); db.commit()
    art = save_artifact(db, job, "assembly", ArtifactType.video, "s3://smoke/does-not-exist/final.mp4", metadata={}, platform="youtube")
    acct = Account(user_id=user.id, platform="youtube", external_page_id="smoke", display_name="smoke")
    db.add(acct); db.commit()

    def make(status):
        pj = PublishJob(project_id=proj.id, account_id=acct.id, artifact_id=art.id, platform="youtube", status=status, title="t")
        db.add(pj); db.commit()
        return str(pj.id)

    for status in (PublishStatus.published, PublishStatus.uploading, PublishStatus.canceled):
        pid = make(status)
        res = publish_video.apply(args=[pid]).get()
        db.expire_all()
        now = db.query(PublishJob).filter(PublishJob.id == pid).first().status
        ok(f"{status.value} job is skipped, not re-uploaded", now == status and res.get("status") in (status.value, "canceled"), f"result={res} status={now.value}")
    for status in (PublishStatus.pending, PublishStatus.scheduled):
        pid = make(status)
        er = publish_video.apply(args=[pid])
        db.expire_all()
        row = db.query(PublishJob).filter(PublishJob.id == pid).first()
        ok(f"{status.value} job is claimed and processed (fails at the missing file, as intended)",
           row.status == PublishStatus.failed and "skipped" not in str(er.result), f"status={row.status.value} error={str(row.error_message)[:80]}")

    # ---------------------------------------------------------------- 2b. encryption at rest + rate limit
    print("\n-- 2b. tokens encrypted in the database; rate limit", flush=True)
    from sqlalchemy import text as _sql
    acct.refresh_token = "smoke-refresh-token-123"
    acct.access_token = "smoke-access-token-456"
    db.commit()
    raw = db.execute(_sql("SELECT refresh_token, access_token FROM accounts WHERE id = :i"), {"i": acct.id}).fetchone()
    ok("stored tokens are encrypted in the database", all(v and v.startswith("enc:v1:") and "smoke-" not in v for v in raw), f"{[v[:14] for v in raw]}")
    db.expire_all()
    back = db.query(Account).filter(Account.id == acct.id).first()
    ok("the app still reads them as plain text", back.refresh_token == "smoke-refresh-token-123" and back.access_token == "smoke-access-token-456")
    codes = [client.post("/input/submit-url", json={**body, "url": "http://127.0.0.1/"}).status_code for _ in range(34)]
    ok("rate limit answers 429 with Retry-After after the limit", 429 in codes and codes.index(429) >= 20, f"first 429 at call {codes.index(429) + 1 if 429 in codes else None}, {codes.count(429)} limited")
    time.sleep(1)

    # ---------------------------------------------------------------- 3. render
    if RENDER:
        print("\n-- 3. full render", flush=True)
        r = client.post("/projects", json={"title": "Smoke render", "platform": "youtube"})
        pid = r.json()["id"]
        r = client.post("/script/generate", json={"topic": "Three surprising facts about octopuses", "platform": "youtube", "style": "educational",
                                                   "tone": "casual", "duration": "30", "project_id": pid})
        ok("script", r.status_code == 200, f"words={r.json().get('word_count') if r.status_code == 200 else r.text[:120]}")
        script = r.json()["script"]
        r = client.post("/script/hooks", json={"topic": "octopuses", "script": script, "project_id": pid})
        ok("hooks", r.status_code == 200 and len(r.json()["hooks"]) == 3)
        r = client.post("/voice/generate", json={"script": script, "tone": "casual", "bg_music": True, "music_style": "suspense", "music_volume": 25, "project_id": pid})
        ok("voice + music", r.status_code == 200 and len(r.content) > 20000, f"{len(r.content)} bytes")
        r = client.post("/video/assemble", json={"project_id": pid, "caption_style": "bold", "caption_position": "bottom"})
        ok("render queued", r.status_code == 200)
        jid = r.json()["job_id"]
        t0 = time.time()
        while time.time() - t0 < 900:
            st = client.get(f"/video/{jid}/status").json()
            if st["status"] in ("complete", "failed"):
                break
            time.sleep(10)
        ok("render finished", st["status"] == "complete", f"{st} in {round(time.time() - t0)}s")
        sc = client.get(f"/video/scenes?project_id={pid}").json()
        q = sc.get("quality") or {}
        print("QUALITY", json.dumps(q), flush=True)
        v = q.get("validation") or {}
        ok("file validation present and passed", bool(v.get("passed")), f"problems={v.get('problems')} checks={v.get('checks')}")
        ok("no plain-colour fallback scenes", q.get("fallback_scenes") == 0, f"fallbacks={q.get('fallback_scenes')} stock={q.get('stock_scenes')}")
        ok("video covers the voice (gap < 1 s)", (q.get("length_gap_s") or 0) < 1.0, f"gap={q.get('length_gap_s')}")

        # ------------------------------------------------------------ 3-xf. cross-fade render: same length, extra cost measured
        if "--crossfade" in sys.argv:
            print("\n-- 3-xf. cross-fade transitions", flush=True)
            rx = client.post("/video/assemble", json={"project_id": pid, "caption_style": "bold", "caption_position": "bottom", "transition": "crossfade"})
            jx = rx.json()["job_id"]
            t0x = time.time()
            while time.time() - t0x < 900:
                stx = client.get(f"/video/{jx}/status").json()
                if stx["status"] in ("complete", "failed"):
                    break
                time.sleep(10)
            qx = client.get(f"/video/scenes?project_id={pid}").json().get("quality") or {}
            vx = qx.get("validation") or {}
            ok("cross-fade render finished and passed the file validation", stx["status"] == "complete" and vx.get("passed") and qx.get("transition") == "crossfade", f"{round(time.time() - t0x)}s vs {q.get('length_gap_s')} hard-cut gap; transition={qx.get('transition')} problems={vx.get('problems')}")
            ok("cross-fade keeps the video in step with the voice (gap < 1 s)", (qx.get("length_gap_s") or 9) < 1.0, f"gap={qx.get('length_gap_s')} av_drift={(vx.get('checks') or {}).get('av_drift_s')}")

        # ------------------------------------------------------------ 3a. LangGraph pipeline: review, revise, go back, resume
        print("\n-- 3a. LangGraph pipeline (start, revise, approve, resume)", flush=True)
        gp = client.post("/projects", json={"title": "Graph smoke", "platform": "youtube"}).json()["id"]
        t0 = time.time()
        g1 = client.post("/graph/start", json={"project_id": gp, "topic": "Three surprising facts about octopuses", "style": "educational", "tone": "casual", "duration": "30"})
        j1 = g1.json() if g1.status_code == 200 else {}
        ok("graph start runs the script stage and waits for review", g1.status_code == 200 and j1.get("status") == "awaiting_review" and j1.get("stage") == "script" and j1.get("output", {}).get("script"),
           f"{g1.status_code} {j1.get('checkpointer')} {str(j1)[:140] if g1.status_code != 200 else str(len(j1.get('output', {}).get('script', '')))+' chars in %.0fs' % (time.time() - t0)}")
        tid = j1.get("thread_id")
        first_script = (j1.get("output") or {}).get("script", "")
        ok("the starting user can read the run", client.get("/graph/" + str(tid)).status_code == 200)
        g2 = client.post("/graph/resume", json={"thread_id": tid, "action": "revise", "feedback": "Open with a surprising number and keep it under 60 words."})
        j2 = g2.json() if g2.status_code == 200 else {}
        ok("revise re-runs the script stage with the feedback", g2.status_code == 200 and j2.get("stage") == "script" and j2.get("output", {}).get("script") not in ("", first_script), f"{g2.status_code} {str(j2)[:120] if g2.status_code != 200 else str(len(j2['output']['script'])) + ' chars'}")
        g3 = client.post("/graph/resume", json={"thread_id": tid, "action": "approve"})
        j3 = g3.json() if g3.status_code == 200 else {}
        ok("approve moves on to the voice stage", g3.status_code == 200 and j3.get("stage") == "voice" and j3.get("output", {}).get("storage_url"), f"{g3.status_code} {str(j3)[:140]}")
        gs = client.get("/graph/" + str(tid)).json()
        ok("state endpoint shows the pending review and the decision history", gs.get("status") == "awaiting_review" and [h["action"] for h in gs.get("history", [])] == ["revise", "approve"], str(gs)[:160])
        g4 = client.post("/graph/resume", json={"thread_id": tid, "action": "goto", "goto_stage": "script", "feedback": "Try a calmer opening."})
        ok("going back to the script stage from the voice review works", g4.status_code == 200 and g4.json().get("stage") == "script", f"{g4.status_code} {g4.text[:100]}")
        ok("an unknown thread is not found", client.post("/graph/resume", json={"thread_id": "nope:123", "action": "approve"}).status_code == 404)
        ok("a bad action is rejected", client.post("/graph/resume", json={"thread_id": tid, "action": "dance"}).status_code == 400)
        if GRAPH_FULL:
            client.post("/graph/resume", json={"thread_id": tid, "action": "approve"})                 # script -> voice
            g5 = client.post("/graph/resume", json={"thread_id": tid, "action": "approve"})            # voice -> assembly (queues a real render)
            j5 = g5.json() if g5.status_code == 200 else {}
            ok("approving the voice queues the render and pauses at assembly review", g5.status_code == 200 and j5.get("stage") == "assembly" and j5.get("output", {}).get("job_id"), f"{g5.status_code} {str(j5)[:140]}")
            early = client.post("/graph/resume", json={"thread_id": tid, "action": "approve"})
            ok("approving before the render finishes is refused (409)", early.status_code == 409, f"{early.status_code}")
            t1 = time.time()
            while time.time() - t1 < 600:
                stj = client.get(f"/video/{j5['output']['job_id']}/status").json()
                if stj["status"] in ("complete", "failed"):
                    break
                time.sleep(10)
            done = client.post("/graph/resume", json={"thread_id": tid, "action": "approve"})
            ok("after the render completes, approve finishes the run", stj["status"] == "complete" and done.status_code == 200 and done.json().get("status") == "complete", f"{stj} {done.status_code} {done.text[:100]}")
        else:
            client.post("/graph/resume", json={"thread_id": tid, "action": "stop"})

        # ------------------------------------------------------------ 3b. thumbnails: candidates are valid and uploadable
        print("\n-- 3b. thumbnail candidates", flush=True)
        from app.services import storage as _st, thumbnail_checks as _tc, youtube_publish as _yp
        t0 = time.time()
        rt = client.post("/export/thumbnail/candidates", json={"project_id": pid})
        cands = rt.json().get("candidates", []) if rt.status_code == 200 else []
        ok("thumbnail candidates created", rt.status_code == 200 and len(cands) >= 1, f"{rt.status_code} {len(cands)} candidates in {time.time() - t0:.0f}s: {[c['source'] for c in cands]}")
        bad, big = [], []
        for c in cands:
            raw = _st.download_bytes(_st.key_from_storage_url(c["storage_url"]))
            res = _tc.check_thumbnail(raw)
            if res.critical:
                bad.append((c["source"], [p.id for p in res.problems]))
            data, mime = _yp.prepare_thumbnail(raw)
            if mime != "image/jpeg" or len(data) > 2 * 1024 * 1024:
                big.append(c["source"])
        ok("every candidate passes the thumbnail validator (no critical problems)", not bad, f"failed={bad}")
        ok("every candidate converts to a JPEG under 2 MB (what YouTube accepts)", not big, f"too big={big}")
        ok("a 16:9 frame candidate exists", any(c["source"] == "frame" for c in cands), "")
        ok("layout templates survive the validator (at least 2 template candidates)", sum(1 for c in cands if c["source"].startswith("template:")) >= 2, f"sources={[c['source'] for c in cands]}")

        # ------------------------------------------------------------ 3c. read-only share link
        print("\n-- 3c. share link", flush=True)
        sh = client.post(f"/share/project/{pid}")
        tok = sh.json().get("token") if sh.status_code == 200 else None
        ok("owner can create a share link", sh.status_code == 200 and bool(tok), f"{sh.status_code}")
        anon = httpx.Client(base_url="http://localhost:8000", timeout=120)          # no Authorization header: a stranger with the link
        v = anon.get(f"/share/view/{tok}")
        vj = v.json() if v.status_code == 200 else {}
        ok("a stranger with the link sees title, script and hooks", v.status_code == 200 and vj.get("title") == "Smoke render" and len(vj.get("script", "")) > 50 and vj.get("has_video"), f"{v.status_code} {str(vj)[:100]}")
        ok("the shared view exposes no account details", not any(k in vj for k in ("email", "user_id", "access_token", "google_sub")), str(list(vj)))
        vv = anon.get(f"/share/view/{tok}/video")
        ok("the stranger can watch the video", vv.status_code == 200 and vv.headers.get("content-type") == "video/mp4" and len(vv.content) > 100000, f"{vv.status_code} {len(vv.content)} bytes")
        ok("a made-up token is a 404", anon.get("/share/view/not-a-real-token").status_code == 404)
        ok("a stranger cannot create or revoke links", anon.post(f"/share/project/{pid}").status_code in (401, 403) and anon.delete(f"/share/project/{pid}").status_code in (401, 403))
        sh2 = client.post(f"/share/project/{pid}")
        ok("a new link replaces the old one", anon.get(f"/share/view/{tok}").status_code == 404 and anon.get(f"/share/view/{sh2.json()['token']}").status_code == 200)
        client.delete(f"/share/project/{pid}")
        ok("revoking stops the link working", anon.get(f"/share/view/{sh2.json()['token']}").status_code == 404)
finally:
    # remove everything this run created
    try:
        db.rollback()
        pids = [p.id for p in db.query(Project).filter(Project.user_id == user.id).all()]
        jids = [j.id for j in db.query(PipelineJob).filter(PipelineJob.project_id.in_(pids)).all()] if pids else []
        if pids:
            db.query(ProjectShare).filter(ProjectShare.project_id.in_(pids)).delete(synchronize_session=False)
            db.query(PublishJob).filter(PublishJob.project_id.in_(pids)).delete(synchronize_session=False)
        if jids:
            db.query(Artifact).filter(Artifact.job_id.in_(jids)).delete(synchronize_session=False)
            db.query(PipelineJob).filter(PipelineJob.id.in_(jids)).delete(synchronize_session=False)
        db.query(Account).filter(Account.user_id == user.id).delete(synchronize_session=False)
        if pids:
            db.query(Project).filter(Project.id.in_(pids)).delete(synchronize_session=False)
        db.query(User).filter(User.id == user.id).delete(synchronize_session=False)
        db.commit()
        print("\ncleanup: test user and its rows removed", flush=True)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        print("\ncleanup failed (test rows left in place):", str(e)[:160], flush=True)

print(f"\nSUMMARY: {sum(results)} passed, {len(results) - sum(results)} failed", flush=True)
sys.exit(0 if all(results) else 1)
