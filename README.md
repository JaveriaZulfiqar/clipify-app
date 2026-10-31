# CLIPIFY
AI-assisted short-form video creation platform: topic → script → voiceover → footage → captions → render → thumbnail →
policy check → YouTube / Facebook.

## Team & Module Ownership
- Javeria Zulfiqar (SP23-BCS-034)
  - Module 2: Multimedia Input Ingestion
  - Module 4: Voice and Audio Production

- Ahsan Ali Abbas (SP23-BCS-009)
  - Module 1: User Authentication and Workspace Management
  - Module 3: Script Generation Engine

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
