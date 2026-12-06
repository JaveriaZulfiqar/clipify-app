# CLIPIFY
AI-assisted short-form video creation platform: topic → script → voiceover → footage → captions → render → thumbnail →
policy check → YouTube / Facebook.

## Team & Work Division

| | Javeria Zulfiqar (CIIT/SP23-BCS-034/ISB) | Ahsan Ali Abbas (CIIT/SP23-BCS-009/ISB) |
|---|---|---|
| Role | Backend, AI pipeline and integration lead | Video, frontend and quality lead |
| Modules | 1, 2, 3, 4, 9, 10 | 5, 6, 7, 8, 11 |
| Also | Deployment (EC2, Nginx, Docker), security, publishing | Repurpose, testing, UI |

Supervisor: Dr. Najmun Nisa.

### Javeria: Modules 1, 2, 3, 4, 9, 10
Authentication and workspaces, input ingestion, script generation, voice and audio, publishing, analytics, plus deployment and security.
Key backend files: `routers/script.py`, `consistency.py`, `hooks.py`, `script_shapes.py`, `topic_safety.py`, `url_safety.py`, `article_extract.py`, `youtube_publish.py`, `facebook_publish.py`, `token_refresh.py`, `secret_box.py`, `analytics.py`, insights.

Feature trace (publishing, screen to database):
`Publish.tsx` -> `/publish/compliance-check` -> `POST /publish` (`routers/publish.py`) -> `publish_jobs` row -> Celery `publish_video` (`tasks.py`, atomic claim) -> `youtube_publish.py` upload with the token decrypted by `secret_box.py` -> thumbnail JPEG under 2 MB -> status written to `publish_jobs` -> `/publish/{id}/status` polling -> hourly `video_metrics`.

### Ahsan: Modules 5, 6, 7, 8, 11
Video assembly, scene rendering, captions and transitions, thumbnails, templates, plus Repurpose, testing and UI.
Key backend files: `video_assembly.py`, `scene_render.py`, `video_editing.py`, `transitions.py`, `output_validation.py`, `thumbnail_layers.py`, `thumbnail_checks.py`, `magic_edit.py`, `highlight_detection.py`.

Feature trace (video assembly, screen to database):
`Video.tsx` -> `POST /video/assemble` (rate limit 20/hour, `routers/video.py`) -> `pipeline_jobs` row + Celery `assemble_video` (`tasks.py`) -> `transcription.py` -> `video_editing.plan_scenes` -> `scene_plan.plan_visuals` -> `scene_render.py` per scene, joined -> one caption pass -> `output_validation.py` -> versioned row in `artifacts` -> progress over WebSocket (`routers/ws.py`) or `/video/{job_id}/status` -> player.

Both authors share the integration of the whole pipeline and the final testing.

## AI assistance
Claude Code (Anthropic) was used as a coding assistant while building this project: for drafting and refactoring code, writing tests and reviewing changes. Each author reviewed the code for their own modules and is responsible for it. The result was checked by:
- 481 backend tests and 20 frontend tests (`cd backend && SECRET_KEY=x venv/bin/python -m pytest tests -q`, `cd frontend && npx vitest run`);
- live end-to-end runs on the deployed site, including a real Facebook Reel publish;
- the 14-check deployment verification (`deploy/verify_live.sh`);
- blind evaluations of caption match and audio/video drift.

The pre-trained models and external services the app uses are listed in [`docs/AI_PIPELINE_AND_PROMPTS.md`](docs/AI_PIPELINE_AND_PROMPTS.md).

## Documentation (code-verified, 2026-10)
| File | What it holds |
|---|---|
| [`docs/PROJECT_AUDIT.md`](docs/PROJECT_AUDIT.md) | architecture, feature status, real pipeline trace, security findings, ranked plan |
| [`docs/AI_PIPELINE_AND_PROMPTS.md`](docs/AI_PIPELINE_AND_PROMPTS.md) | every model/service and every prompt, with validation and fallbacks |
| [`docs/TEST_EVIDENCE.md`](docs/TEST_EVIDENCE.md) | commands run, actual results, known gaps |
| [`docs/PRESENTATION_60_PERCENT.md`](docs/PRESENTATION_60_PERCENT.md) | presentation outline, demo script, honest Q&A |
| [`docs/kaggle/`](docs/kaggle/) | GPU proof-of-concept notebook (proposed — see its README for status) |

## Run everything with Docker (recommended)
```bash
cp .env.example .env        # then fill in the keys; SECRET_KEY is required
docker compose up -d        # postgres, redis, minio, app (API), worker (Celery)
# while editing backend code, add auto-reload:  docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
cd frontend && npm install && npm run dev
```
The API is at http://localhost:8000 (docs at `/docs`). The `app` container applies database migrations on start.

### Without Docker
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload      # needs Postgres, Redis and MinIO/S3 running, and ffmpeg on PATH
celery -A app.celery_app worker -B --loglevel=info --concurrency=1
```

## Tests
```bash
python3 -m venv .venv-test && .venv-test/bin/pip install -r backend/requirements-dev.txt
.venv-test/bin/python -m pytest backend/tests          # backend (unit tests; no network, no API keys)
cd frontend && npx vitest run && npx tsc --noEmit -p tsconfig.app.json
```
Evaluation scripts that call the real services (need keys): `backend/scripts/consistency_eval.py` (script quality) and
`backend/scripts/footage_relevance_eval.py` (does the chosen footage match the narration).

## Configuration
Everything is read from `.env` (see `.env.example`). Free tiers of every external service are used on purpose; the
limits that follow from that are listed in `docs/PROJECT_AUDIT.md`.
