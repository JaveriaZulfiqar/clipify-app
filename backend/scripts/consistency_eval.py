"""Measures how consistent script generation is on a fixed set of topics.

Run inside the app container (it creates a throwaway user and calls the real
HTTP API on localhost):

    python scripts/consistency_eval.py [rounds]

For every topic it records the time taken, how many model calls the checks
needed, which checks failed, and how close the word count is to the target.
Run it before and after a prompt change and compare the summary lines.
"""
import statistics
import sys
import time
import uuid

import httpx

from app.auth_utils import create_access_token
from app.database import SessionLocal
from app.models import Artifact, ArtifactType, PipelineJob, User

TOPICS = [
    ("Three surprising facts about volcanoes", "educational", "casual", "English", "30"),
    ("Why sleep matters more than gym for fat loss", "listicle", "energetic", "English", "45"),
    ("The real story of the Titanic's last night", "storytelling", "formal", "English", "60"),
    ("5 habits that quietly ruin your focus", "listicle", "casual", "English", "30"),
    ("How black holes actually work", "educational", "casual", "English", "45"),
    ("Morning routine of people who never feel tired", "motivational", "energetic", "English", "30"),
    ("What happened to the Library of Alexandria", "storytelling", "casual", "English", "60"),
    ("Why your phone battery dies faster every year", "news", "formal", "English", "30"),
    ("The cheapest ways to learn a language fast", "cash-cow", "energetic", "English", "45"),
    ("How octopuses think with their arms", "educational", "casual", "English", "30"),
    ("Cómo ahorrar dinero sin sentir que sacrificas nada", "listicle", "casual", "Spanish", "30"),
    ("نیند کم ہونے کے نقصانات", "educational", "casual", "Urdu", "30"),
]


def main(rounds: int = 1) -> None:
    db = SessionLocal()
    sub = "eval-" + uuid.uuid4().hex[:8]
    user = User(google_sub=sub, email=f"{sub}@example.com", name="Eval")
    db.add(user)
    db.commit()
    token = create_access_token({"sub": sub, "email": user.email, "name": "Eval"})
    client = httpx.Client(base_url="http://localhost:8000", headers={"Authorization": f"Bearer {token}"}, timeout=180)

    rows = []
    for r in range(rounds):
        for topic, style, tone, language, duration in TOPICS:
            pid = client.post("/projects", json={"title": topic[:60], "platform": "youtube"}).json()["id"]
            t0 = time.time()
            resp = client.post("/script/generate", json={
                "topic": topic, "style": style, "tone": tone, "language": language,
                "duration": duration, "platform": "youtube", "project_id": pid,
            })
            secs = time.time() - t0
            if resp.status_code != 200:
                rows.append({"topic": topic, "ok": False, "secs": secs, "err": resp.text[:120]})
                print("FAIL", topic[:40], resp.text[:100], flush=True)
                continue
            data = resp.json()
            art = (db.query(Artifact).join(PipelineJob, Artifact.job_id == PipelineJob.id)
                   .filter(PipelineJob.project_id == pid, Artifact.type == ArtifactType.script)
                   .order_by(Artifact.version_number.desc()).first())
            q = (art.metadata_json or {}).get("quality", {}) if art else {}
            target = q.get("target_words") or round(int(duration) * 2.5)
            row = {"topic": topic, "ok": True, "secs": secs, "attempts": q.get("attempts", 1),
                   "remaining": q.get("remaining", []), "ratio": data["word_count"] / target, "hooks": len(data["hooks"])}
            rows.append(row)
            print(f"{'OK  ' if not row['remaining'] else 'WARN'} {secs:5.1f}s attempts={row['attempts']} "
                  f"words={data['word_count']}/{target} {topic[:40]} {row['remaining']}", flush=True)

    done = [x for x in rows if x["ok"]]
    print("\n--- summary ---")
    print(f"requests: {len(rows)}  succeeded: {len(done)}")
    if done:
        print(f"first-try pass: {sum(1 for x in done if x['attempts'] == 1)}/{len(done)}")
        print(f"checks still failing after retries: {sum(1 for x in done if x['remaining'])}/{len(done)}")
        print(f"median time: {statistics.median(x['secs'] for x in done):.1f}s   slowest: {max(x['secs'] for x in done):.1f}s")
        ratios = [x["ratio"] for x in done]
        print(f"length vs target: min {min(ratios):.2f}  median {statistics.median(ratios):.2f}  max {max(ratios):.2f}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
