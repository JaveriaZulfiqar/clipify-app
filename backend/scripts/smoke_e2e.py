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
from app.models import (Account, Artifact, ArtifactType, PipelineJob, Project, PublishJob, PublishStatus, User)
from app.services.artifacts import save_artifact

RENDER = "--no-render" not in sys.argv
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
finally:
    # remove everything this run created
    try:
        db.rollback()
        pids = [p.id for p in db.query(Project).filter(Project.user_id == user.id).all()]
        jids = [j.id for j in db.query(PipelineJob).filter(PipelineJob.project_id.in_(pids)).all()] if pids else []
        if pids:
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
