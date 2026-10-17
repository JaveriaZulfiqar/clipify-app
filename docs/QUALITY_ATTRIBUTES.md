# Clipify — scalability, maintainability and the other qualities (as built, with the limits)

Labels: **Measured** (a number from a run, source named), **In place** (exists in the repo, checked), **Not done** (a known gap, not hidden).
Nothing here is a load-test claim beyond what is stated: the system has not been tested with many simultaneous users.

## 1. Scalability
| Part | What exists | Limit / next step |
|---|---|---|
| Web/API | One FastAPI (uvicorn) process behind host nginx; stateless apart from the database, Redis and object storage, so more copies can run. **In place** | Single container, single uvicorn worker, on a 2 vCPU / 8 GB machine. `docker-compose.yml` still starts the app with `--reload` (a development setting): **Not done** for production, remove it and bake code into the image. |
| Rendering (the heavy part) | Celery worker, `--concurrency=1`: one render at a time per worker, because a load test in an earlier phase showed Whisper + MoviePy + FFmpeg swap under constrained RAM (comment in `docker-compose.yml`). Scale by adding worker replicas. **In place** | **Measured** (live, 2026-10-18): hard-cut render 112 s, cross-fade 128 s for a ~20 s video; so one worker finishes roughly 25-30 such videos an hour (arithmetic from those two numbers, not a load test). A queue forms beyond that. |
| Voice | Edge-TTS is a remote service (about 2-3 s). Optional Kokoro runs on the server CPU at **1.64x real time (measured)**, in the app container. | Kokoro blocks one thread per request while it speaks (run in a thread pool); heavy use needs its own service. |
| Language model | Groq free tier: shared per-minute limit and a **daily cap of 200,000 tokens (measured, it was exhausted on 2026-10-18)**. Friendly 429 with a wait time instead of a crash. | The real ceiling for the number of scripts per day is the provider's quota, not the servers. A paid tier or a second provider is the fix. |
| Protection | Per-user rate limits on every endpoint that spends quota or CPU (Redis, in-memory fallback). **Measured:** the 31st call in a window returns 429. | Limits are hand-chosen, not tuned on traffic. |
| Database / files | PostgreSQL and S3-compatible storage (MinIO here; S3 in the cloud) with Alembic migrations (13). **In place** | One database instance; no replica or backup schedule is configured in the repo: **Not done**. |
| GPU work | Not required to run the product. Kaggle was used only to evaluate models (voice, video, thumbnails). | AI video (Wan) was **measured at about 340 s per 2 s clip** on a T4: not viable in the app. |

## 2. Maintainability
- **Structure:** routers (HTTP) call services (logic) which call models; one concern per file (`topic_safety.py`, `hooks.py`, `consistency.py`, `transitions.py`, `secret_box.py`, `rate_limit.py`, `tts_kokoro.py`…). About 13,000 lines of backend and 13,000 lines of frontend (TypeScript). **In place**
- **Tests:** 197 backend tests and 4 frontend tests pass; the type-checker is clean. Live smoke scripts (`scripts/smoke_e2e.py`, `live_crossfade.py`, `live_kokoro.py`) exercise the deployed system and clean up after themselves. **Measured** (latest runs: 56/56, 61/61, 4/4, 5/5). **Not done:** no CI pipeline runs the tests on each commit; frontend tests are few.
- **Schema changes** are versioned migrations (Alembic), applied by hand after a deploy. **In place**
- **Dependencies:** pinned or bounded in `requirements*.txt`; optional features (CLIP re-ranking, Kokoro, LangGraph) are separate or guarded so the core still runs without them. **Gap:** the Docker image has not been rebuilt since several packages were installed by hand in the running containers (langgraph, Kokoro stack); a rebuild is needed before a clean redeploy.
- **Documentation:** every module, decision and measurement is written down in `docs/` with its evidence and its limits.
- **Prompts as code:** `PROMPT_VERSION` in `consistency.py`, plus checks that retry only with the exact problem named.

## 3. Reliability and graceful failure
- Every optional or external dependency has a fallback: Kokoro to Edge-TTS, Postgres checkpoints to in-memory for the graph, Redis to in-memory rate limits, CLIP re-rank off by default, AI scenes to stock footage.
- Output validator (ffprobe) on every render: size, fps, codecs, audio/video drift (**measured** 0.011-0.081 s), length against the voice.
- Publishing: atomic claim so a job cannot upload twice; retry on 5xx for thumbnails; clear error text for the 403 case; pre-flight channel check (**now verified on a real verified channel**).
- Pipeline state: LangGraph checkpoints per thread in Postgres, so a run can be resumed after a restart. **Measured** (smoke): run through a real render.

## 4. Security and privacy
- Google OAuth sign-in, JWT with logout blocklist, optional TOTP 2FA; YouTube tokens and the 2FA secret **encrypted at rest** (Fernet, key from the environment); SSRF guard on URL input; share links store only a token hash, expire in 14 days and are revocable; ownership checks on projects and graph runs; topic safety gate before generation.
- **Not done:** secrets rotation procedure; dependency vulnerability scanning; the Wav2Lip licence limit (research / non-commercial) for the photoreal presenter.

## 5. Observability and operations
- Docker health checks for the database, cache and storage; restart policies; application logs through Docker. **In place**
- **Not done:** metrics, alerting, tracing, a status page, automated backups. Costs: the EC2 machine bills while running; stop it when not in use.

## 6. Usability and honesty features
- Guided pipeline with review pauses; "Render check" shown to the user; friendly messages for provider limits; settings that start from saved preferences.
- Claims are limited to measurements: blind tests for voice (Kokoro 4.0 vs Ava 2.7, one listener), footage and thumbnails are reported with their sample sizes.

## 7. What I would do next, in order
1. Remove `--reload`, rebuild the images (adds the hand-installed packages), add a CI job that runs the tests.
2. A second worker replica and a proper load test (10-20 simultaneous renders) to replace the estimate above.
3. Backups and basic metrics; a second language-model provider for quota resilience.
