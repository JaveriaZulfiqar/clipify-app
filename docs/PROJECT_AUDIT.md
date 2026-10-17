# Clipify — Project Audit (code-verified)

**Audit date:** 2026-10-17 · **Branch:** `main` · **Method:** read the repository, ran the checks listed in
[`TEST_EVIDENCE.md`](TEST_EVIDENCE.md). Nothing below is taken from old notes, UI labels or installed packages unless it
is marked as such.

**Status legend:** ✅ verified (executed or read in code and exercised) · 🟡 partial · ❔ unverified (code exists, never
run end to end in this audit) · 🗺️ planned · ⛔ broken / blocked

---

## 1. What Clipify is

A web app that turns a topic (or a URL) into a short vertical video and publishes it:
**topic → script → voice → word timings → scenes → footage (stock / AI / presenter) → captions → render → thumbnail →
policy check → YouTube / Facebook**. A user can also edit one section of a finished video, make thumbnails in a
layer-based editor, and repurpose a long video into shorts.

**Target users:** solo short-form creators and small channels who want a first draft video without editing software.
**Scope of the prototype:** one user at a time on a single small server (2 CPU, no GPU), using free tiers of every external
service. Free tiers are the main reason for the fallbacks and limits described below.

## 2. Repository state

| Item | Finding |
|---|---|
| Commits | 40 commits, 2026-04-20 → 2026-08-15 (last: *Phase 6 — Templates*) |
| Uncommitted work | **69 modified + 58 untracked files** — everything built since mid-August (presenter/lip-sync, Studio, compliance, style references, consistency checks, music, regeneration, migrations 0005–0011) is **not in git history** ⛔ risk |
| Secrets | `.env` is git-ignored and not tracked ✅. Names of keys in `.env`/`.env.example` checked; values were never printed |
| `.env.example` | Was out of date; **updated 2026-10-17** with the optional knobs (`YOUTUBE_API_KEY`, `POLLINATIONS_API_KEY`, `WHISPER_MODEL_SIZE`, `PRESENTER_MODE`, `HF_VIDEO_SPACE`, model paths) and a note that `SECRET_KEY` is now required |
| `.gitignore` | Did not ignore `backend/celerybeat-schedule` or `backend/models/*.onnx`; **fixed 2026-10-17** |
| Docs | `README.md` was from April; **refreshed 2026-10-17**. No `docs/` folder existed — this folder is new |
| Size | ≈10.8 k lines of Python (`backend/app`), ≈12.6 k lines of TS/TSX (`frontend/src`) |

## 3. Component map

| Layer | Implementation (verified in code) | Status |
|---|---|---|
| Frontend | React 18 + Vite + TypeScript + Tailwind/shadcn; 22 pages; `react-konva` for the thumbnail editor; WebSocket status in `Video.tsx`. Token kept in `localStorage` (`clipify_token`). Firebase is used for script history (`hooks/useFirebase.ts`). `@tanstack/react-query` is installed but **not used** | ✅ |
| Backend API | FastAPI, 17 routers, **102 endpoints** (`backend/app/main.py`) | ✅ |
| Auth | Google OAuth (Authlib) → HS256 JWT (24 h), token blocklist on logout, optional TOTP 2FA (`pyotp`) | ✅ built · 🟡 hardening gaps (§7) |
| Database | PostgreSQL 15, SQLAlchemy 2, Alembic (11 migrations). Tables: `users, accounts, projects, pipeline_jobs, artifacts, publish_jobs, video_metrics, templates, preferences, brand_kits, token_blocklist` | ✅ |
| Workers | Celery + Redis; **8 tasks** (`assemble_video, regenerate_scene, recaption_video, export_video_variant, repurpose_video, publish_video, poll_all_published_videos, ping`); concurrency 1; embedded beat (hourly stats poll) | ✅ |
| Storage | S3-compatible (`boto3`): MinIO in Docker; versioned artifact keys | ✅ |
| Real-time | Redis pub/sub → `/ws/…` WebSocket for progress text; polling remains the source of truth | ✅ |
| Media | FFmpeg (grade, captions via ASS, concat, mux), MoviePy (scene composition), PIL/OpenCV/numpy | ✅ |
| External AI/APIs | Groq (LLM + Whisper), Edge-TTS, Pexels, Hugging Face Spaces, YouTube Data API, Facebook Graph API, Google Trends (`pytrends`) | see [`AI_PIPELINE_AND_PROMPTS.md`](AI_PIPELINE_AND_PROMPTS.md) |
| Tests | Backend: **79 pytest tests** (consistency checks, URL safety, secret key, output validator incl. real FFmpeg files, scene plan with mocked LLM, style references, benchmark helpers). Frontend: 1 placeholder test. **No API/integration tests, none of the 8 Celery tasks tested** | 🟡 improved, still thin |
| Deployment | Docker Compose (postgres, redis, minio, app, worker) behind host nginx + Let's Encrypt on one EC2 instance (`nip.io` host). App runs `uvicorn --reload` with the source mounted from the host | ✅ works · 🟡 dev-style |

```mermaid
flowchart LR
  U[User browser<br/>React SPA] -->|HTTPS| N[nginx]
  N -->|static| FE[/var/www/clipify/]
  N -->|API + WebSocket| API[FastAPI app]
  API --> PG[(PostgreSQL)]
  API --> S3[(MinIO / S3)]
  API -->|enqueue| R[(Redis)]
  R --> W[Celery worker<br/>FFmpeg · MoviePy · Whisper · Wav2Lip]
  W --> PG
  W --> S3
  W -->|progress pub/sub| R
  R -->|WebSocket| API
  API --> G[Groq LLM / Whisper]
  W --> G
  W --> PX[Pexels]
  W --> HF[Hugging Face Spaces]
  W --> YT[YouTube API]
  W --> FB[Facebook Graph API]
  API --> TTS[Edge-TTS]
```

## 4. Real end-to-end flow (traced from code)

The pipeline is **user-driven, one page per stage**; each stage is an HTTP call that saves a versioned `Artifact`.
Only the heavy stages run in Celery.

| # | Stage (page) | Entry point | Output | Runs in |
|---|---|---|---|---|
| 1 | Input (`Input.tsx`) | `POST /input/submit-text`, `/submit-url`, `/reference/creator`, `/reference/media` | topic text / page text (3000 chars) / style profile | API |
| 2 | Script (`Script.tsx`) | `POST /script/generate`, `/script/hooks`, `/script/trending` | script + 3 hooks (artifact `script`) | API → Groq |
| 3 | Voice (`Voice.tsx`) | `POST /voice/generate` | MP3 (voice + optional music) (artifact `voice`) | API → Edge-TTS → FFmpeg |
| 4 | Video (`Video.tsx`) | `POST /video/assemble` → `assemble_video` | `final.mp4` + caption-free `graded.mp4` (artifact `video`) | **Celery** |
| 4b | Edit a section | `POST /video/regenerate-scene`, `/replace-range`, `/export/recaption` | new version of the video | **Celery** |
| 5 | Export (`Export.tsx`) | `/export/thumbnail*`, `/export/video-variant` | thumbnails (artifact `thumbnail`), 1:1 / 16:9 / 9:16 variants | API / Celery |
| 6 | Publish (`Publish.tsx`) | `POST /publish/compliance-check`, `POST /publish` → `publish_video` | video on YouTube / Facebook; thumbnail set | **Celery** |
| 7 | Analytics | `/analytics/*`, hourly `poll_all_published_videos` | views/likes, hook score, suggestions | API / beat |

Side flows: **Studio** (`/studio/*`, thumbnail editor), **Repurpose** (`/repurpose/*`, long video → shorts), **Templates**,
**Brand kit**, **Preferences**, **Projects/versions history**.

**Disconnected or missing stages**
- There is no automatic "autopilot" run: the user clicks through each stage. (By design — each page is a review point.)
- Facebook publishing code exists but has **never been run against a real Page** ❔.
- Stage 1 `submit-url` returns raw page text; it is not summarised or fact-checked before use.
- Footage relevance is **not measured** anywhere (see plan item P4).

## 5. Feature inventory

| Feature | Files | Input → output | Validation / evidence | Limitations | Status |
|---|---|---|---|---|---|
| Google sign-in + JWT + logout blocklist | `routers/auth.py`, `auth_utils.py`, `dependencies.py` | OAuth code → JWT | exercised in earlier sessions; no automated test | JWT in `localStorage`; default `SECRET_KEY` fallback (§7) | ✅ |
| TOTP 2FA | `routers/auth.py` | secret + QR → verify | read in code | secret stored in DB in plain text | ❔ |
| Topic / URL / reference input | `routers/input.py`, `services/creator_style.py` | text/URL/video/image → content / style profile | style functions run on server 2026-10-08 | URL fetch has no SSRF guard (§7); image reference gives colour palette only | 🟡 |
| Script + hooks | `routers/script.py`, `services/consistency.py` | topic + settings → script, 3 hooks | 12-topic eval on server (see evidence) | no fact-checking; free-tier rate limits | ✅ |
| Style reference (creator / own video) | `creator_style.py`, `routers/input.py` | channel URL or video → profile → script | pasted-transcript path run end to end | channel lookup needs reconnected YouTube account; YouTube blocks transcript fetch from the server IP | 🟡 |
| Voice (14 languages + English) + 9 original music tracks | `routers/voice.py`, `scripts/generate_music.py`, `app/music/` | script → MP3 | pace check recorded; run in e2e | Edge-TTS is an unofficial Microsoft service; music does not duck under speech; non-English not tested end to end | ✅ en · ❔ others |
| Word timings + scene plan | `transcription.py`, `video_editing.py` | MP3 → words → scenes | caption match 0.90–0.99 in 4 runs | Whisper "base" can mishear; a dropped last sentence is recovered by `consistency.py` | ✅ |
| Footage per scene (stock) | `stock_footage.py`, `scene_plan.py`, `video_assembly.py` | scene text → Pexels clip | 7–8 real-footage scenes, 0 fallbacks per run | relevance not measured | 🟡 |
| AI scenes | `ai_video.py`, `image_gen.py` | prompt → image → short clip via HF Space | gated by `clip_checks` | free GPU quota ≈ 4 min/day; keyless Pollinations blocked from AWS IPs | 🟡 |
| Presenter: cartoon avatar | `presenter.py` | audio → drawn character animation (no model) | rendered on server earlier | not true lip-sync | ✅ |
| Presenter: photoreal (Wav2Lip ONNX) | `lipsync.py`, `photo_cutout.py` | face photo + audio → talking head | rendered on server earlier | 8–10 min per minute of video on CPU; 96 px mouth patch looks soft | 🟡 |
| Captions (word-by-word, 5 fonts, positions) | `visual_effects.py` | SRT → ASS burn-in | visually checked earlier | Urdu/other scripts font coverage untested | ✅ en |
| Change a section (regenerate) | `tasks.py::regenerate_scene`, `clip_checks.py` | seconds range + description → new version | audio MD5 identical, duration, outside-range diff, novelty check — run on server earlier | one section at a time | ✅ |
| Thumbnails + Studio editor | `thumbnail*.py`, `routers/studio.py`, `Studio.tsx` | script/video → candidates / layers | API calls pass in e2e; editor UI not re-tested after changes | custom-thumbnail upload needs a phone-verified YouTube channel | ✅ API · ❔ UI |
| Policy check | `services/compliance.py` | title, description, script → items | status `pass` in e2e | reduces risk, cannot guarantee | ✅ |
| Publish to YouTube (+schedule) | `youtube_publish.py`, `tasks.py::publish_video` | video → upload | published successfully earlier (user report); thumbnail step 403 explained | stored account has no refresh token until reconnect; **no idempotency / visibility-timeout guard for scheduled jobs** (§7) | ✅ · 🟡 |
| Publish to Facebook Reels | `facebook_publish.py` | video → Reel | **never run live** | needs Page + app review | ❔ |
| Analytics + hook score + suggestions | `analytics.py` | stats / hook text → numbers / list | hook-score: reasoning-model token budget fix noted in code | heuristic, not a trained model | ❔ |
| Repurpose long video → shorts | `highlight_detection.py`, `tasks.py::repurpose_video` | video → Whisper → Groq picks segments → clips | not re-run in this audit | reads transcript only (does not "watch" video) | ❔ |
| Templates, Brand kit, Preferences, Versions | `routers/templates.py` etc. | CRUD | not re-run | — | ❔ |

## 6. Orchestration, LangGraph, embeddings, retrieval — actual usage

| Technology | In code? | Evidence |
|---|---|---|
| LangGraph | **Yes (since 2026-10-18)** | `services/pipeline_graph.py`, `routers/graph.py`, `GuidedPipeline.tsx`: script → voice → video with a review pause after each stage, checkpoints in Postgres (`langgraph-checkpoint-postgres`). It wraps the existing stage code; it does not replace the `PipelineJob` state the older Pipeline page uses, so the two coexist. LangChain is still not used. |
| Embeddings / vector DB / RAG | **No** | `services/feedback.py` docstring: plain SQL ranking of the user's own best videos, "deliberately no embeddings/pgvector" |
| MCP (Model Context Protocol) | **Yes** | `app/mcp_server.py` exposes `get_trends` (Google Trends), `get_hashtags` and `get_competitor_topics` (both are **LLM-generated text**, not scraped competitor data); called over stdio from `/script/trending` |
| Task queue | Yes | Celery + Redis (§3) |
| Retry / repair loops | Yes, hand-written | `script.py` (≤3 attempts with named problems), `creator_style.py` (3 tries), `_post_groq` (429/5xx backoff), Celery `max_retries=1` on export/recaption/regenerate |

**Honest reading:** the current design is a linear pipeline with user review at every stage plus a few local retry loops.
LangGraph would not add persistence (Postgres already stores stage state). See plan item P8 for when it *would* help.

## 7. Security and reliability findings (all read in code)

| ID | Sev. | Finding | Where | Suggested fix |
|---|---|---|---|---|
| S1 | **High** · ✅ fixed in code, not yet deployed | **SSRF**: `/input/submit-url` fetches any URL the user gives, from inside the server network (could reach `localhost`, MinIO, Redis, cloud metadata `169.254.169.254`) | `routers/input.py::submit_url` | allow only http/https; resolve host and reject private/loopback/link-local IPs; cap redirects and size |
| S2 | **High** · ✅ fixed in code, not yet deployed | **Duplicate publish risk**: scheduled publishes use Celery `eta` on Redis with the default 1-hour visibility timeout, and `publish_video` only skips `canceled` jobs (no guard against `uploading`/`published`) | `celery_app.py`, `tasks.py::publish_video` | set `visibility_timeout` > longest schedule; return early if status ∈ {uploading, published} |
| S3 | Medium | OAuth access/refresh tokens and TOTP secrets stored **unencrypted** in Postgres | `models/account.py`, `models/user.py` | encrypt at rest (e.g. Fernet key from env) |
| S4 | Medium · ✅ fixed in code, not yet deployed | `SECRET_KEY` falls back to a public default (`"clipify_secret_key"`) if the env var is missing | `auth_utils.py` | refuse to start without it |
| S5 | Medium | No rate limiting on any endpoint (Groq/Pexels free quotas can be burned by one user) | whole API | per-user limits on `/script`, `/voice`, `/video` |
| S6 | Low | JWT in `localStorage` (XSS-exposed); acceptable for a prototype, should be stated | `AuthContext.tsx` | httpOnly cookie later |
| S7 | Low | `uvicorn --reload` + host-mounted source in the "production" container | `docker-compose.yml` | separate compose override for prod |
| R1 | Medium | Worker restart kills the running render; no resume (happened once; job had to be marked failed by hand) | `celery_app.py` (failure signal only marks failed) | per-scene checkpointing, or document "do not restart while rendering" |
| R2 | Low | Duplicate frame-quality helpers: `clip_checks.check_generated_clip` and `consistency.frame_problem` | services | consolidate |

## 8. Ranked gaps and improvement plan

Scoring: **Impact** on correctness/quality/demo · **Effort** (S ≤ ½ day, M ≈ 1 day, L > 1 day) · **Risk** of breaking
working behaviour. Items marked ✋ need approval before work starts.

| Rank | ID | Change | Why (evidence) | Impact | Effort | Risk | Demo value |
|---|---|---|---|---|---|---|---|
| 1 | P1 ✋ | **Commit the unversioned work** in logical commits; add `celerybeat-schedule` and `backend/models/*.onnx` to `.gitignore` | 127 files only exist on this laptop and the server (§2) | High | S | Low | Shows history/progress |
| 2 | P2 | **Fix S1 (SSRF) and S2 (publish idempotency + visibility timeout) and S4 (secret key)** | verified code defects (§7) | High | S | Low | Credible security answer |
| 3 | P3 | **Output integrity validator** after every render: video+audio stream present, resolution, fps, duration vs voice, A/V drift; stored in the quality record and shown in "Render check" | CLAUDE.md asks for validation; today only `ffprobe duration` exists in export | High | S–M | Low | Measurable, easy to demo |
| 4 | P4 | **Footage-relevance evaluation**: a small benchmark comparing keyword search (baseline) vs the LLM scene plan, scored by CLIP similarity | relevance is claimed but never measured | High | M | Low (offline tool, no production dependency) | **Best "model-level" evidence** |
| 5 | P5 | **Tests**: pytest for `scene_plan` parsing (mocked), validator (synthetic FFmpeg clips), API smoke tests; fix `.env.example`; refresh README | tests are thin; docs stale | Medium | M | Low | Evidence of engineering practice |
| 6 | P6 ✋ | **Kaggle GPU proof of concept**: run the P4 benchmark (CLIP) on a Kaggle T4/P100 notebook vs CPU, record runtime | supervisor asked for GPU use; app must not depend on it | Medium | M | Low | Answers the GPU question honestly |
| 7 | P7 ✋ | Encrypt stored tokens (S3), per-user rate limits (S5) | verified gaps | Medium | M | Medium (migration) | Security story |
| 8 | P8 ✋ | **LangGraph decision**: only prototype an optional "autopilot" graph (script → gates → voice → render) if the supervisor wants automatic runs; otherwise keep current design | no persistence benefit today; adds dependencies | Low–Med | M–L | Medium | Only if asked |
| — | not planned | Transitions/crossfades (needs re-encode → slower renders), vector DB / RAG (no retrieval need exists), paid GPU hosting | cost / no clear need | | | | |

### Status after the 2026-10-17 session

| Item | Status | What exists | What is **not** verified |
|---|---|---|---|
| P1 commit | ⏳ waiting for approval | — | — |
| P2 S1 SSRF | ✅ code + 22 offline tests | `services/url_safety.py`, used by `/input/submit-url`; blocks private/loopback/link-local/metadata addresses, re-checks every redirect, caps body size | not deployed; not exercised over HTTP on the server |
| P2 S2 publish | ✅ code | atomic claim in `tasks.py::publish_video` (a second delivery is skipped), Celery `visibility_timeout` = 7 days | not deployed; the claim has no automated test (needs the database) |
| P2 S4 secret | ✅ code + 4 tests | `auth_utils.py` refuses to start without a private `SECRET_KEY`; `CLIPIFY_ALLOW_DEV_SECRET=1` for local dev | not deployed — confirm the server `.env` holds a private key first (the local `.env` does; the default value is not in it) |
| P3 validator | ✅ code + 11 tests (3 with real FFmpeg files) | `services/output_validation.py`, called in `assemble_video`; unusable file fails the render, other differences stored in the quality record and shown on the Video page | not deployed; not run on a real render yet |
| P4 benchmark | 🟡 tool ready, **not run** | `scripts/footage_relevance_eval.py` + 12 fixed scripts; needs `PEXELS_API_KEY` (not in the local `.env`) and a CLIP model download | no relevance numbers exist yet |
| P5 tests/docs | ✅ | 79 tests; README, `.env.example`, `.gitignore`, `requirements-dev.txt` | — |
| P6 Kaggle | 🟡 proposed | notebook + dataset script + README in `docs/kaggle/` | **never run** — no speed-up or quality claim is made |
| P7, P8 | ⏳ not started | — | — |

**Blocker this session:** the EC2 SSH rule did not allow this machine's current IP, so nothing could be deployed or run on the
server (see `TEST_EVIDENCE.md` §G).
