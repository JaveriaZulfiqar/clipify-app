#!/usr/bin/env bash
# Deploys the current checkout to the EC2 server from this Mac. Run it with the server already started and SSH allowed:
#
#   SSH_KEY=~/Desktop/clipify_key.pem HOST=ubuntu@65.2.157.71 deploy/ship.sh
#
# What it does, in order (it stops at the first failure):
#   1. refuses to continue if a render is running (restarting the worker would kill it)
#   2. rsyncs backend/ (never the virtualenv, model weights `/models`, .env, outputs or caches)
#   3. builds the frontend with an empty API base and refuses to ship a bundle that contains localhost:8000
#   4. rsyncs the frontend into /var/www/clipify
#   5. rsyncs deploy/ (scripts and the nginx template) and docker-compose files
#   6. runs the database migrations
#   7. restarts app and worker
# It does NOT touch nginx (the live file was edited by certbot and by hand: patch it separately) and does not rebuild images
# (add REBUILD=1 to run `docker compose build` first; that also installs the Kokoro voice stack and takes several minutes).
set -euo pipefail

SSH_KEY="${SSH_KEY:-$HOME/Desktop/clipify_key.pem}"
HOST="${HOST:-ubuntu@65.2.157.71}"
REMOTE_DIR="${REMOTE_DIR:-clipify}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSH=(ssh -i "$SSH_KEY" -o ConnectTimeout=15 -o StrictHostKeyChecking=accept-new "$HOST")
RSYNC_SSH="ssh -i $SSH_KEY -o ConnectTimeout=15"

say() { printf '\n== %s\n' "$*"; }

say "checking the server answers"
"${SSH[@]}" "cd $REMOTE_DIR && docker compose ps --format '{{.Service}} {{.State}}'" || { echo "cannot reach the server over SSH (is it started, and is this Mac's IP allowed on port 22?)" >&2; exit 1; }

say "checking no render is running"
active="$("${SSH[@]}" "cd $REMOTE_DIR && docker compose exec -T worker celery -A app.celery_app inspect active 2>/dev/null | grep -c 'app.tasks' || true")"
if [ "${active:-0}" != "0" ] && [ "${FORCE:-0}" != "1" ]; then
  echo "a task is running on the worker ($active). Wait for it, or run with FORCE=1 to restart anyway." >&2; exit 1
fi

say "syncing backend"
rsync -az --delete -e "$RSYNC_SSH" \
  --exclude '/venv' --exclude '/models' --exclude '.env' --exclude '/outputs' --exclude '/app/outputs' --exclude '__pycache__' --exclude '.pytest_cache' \
  --exclude 'celerybeat-schedule*' --exclude '*.pyc' \
  "$ROOT/backend/" "$HOST:$REMOTE_DIR/backend/"

say "building frontend"
( cd "$ROOT/frontend" && VITE_API_BASE_URL= npm run build >/dev/null )
if grep -rqs "localhost:8000" "$ROOT/frontend/dist"; then echo "the bundle contains localhost:8000: refusing to ship it" >&2; exit 1; fi
"${SSH[@]}" "sudo mkdir -p /var/www/clipify && sudo chown -R \$(id -u):\$(id -g) /var/www/clipify"
rsync -az --delete -e "$RSYNC_SSH" "$ROOT/frontend/dist/" "$HOST:/var/www/clipify/"

say "syncing deploy scripts and compose files"
rsync -az -e "$RSYNC_SSH" "$ROOT/deploy/" "$HOST:$REMOTE_DIR/deploy/"
rsync -az -e "$RSYNC_SSH" "$ROOT/docker-compose.yml" "$ROOT/docker-compose.dev.yml" "$ROOT/.env.example" "$HOST:$REMOTE_DIR/"

if [ "${REBUILD:-0}" = "1" ]; then
  say "rebuilding images (several minutes)"
  "${SSH[@]}" "cd $REMOTE_DIR && docker compose build"
  "${SSH[@]}" "cd $REMOTE_DIR && docker compose up -d"
fi

say "migrating the database"
"${SSH[@]}" "cd $REMOTE_DIR && docker compose exec -T app alembic upgrade head && docker compose exec -T app alembic current"

say "restarting app and worker"
"${SSH[@]}" "cd $REMOTE_DIR && docker compose restart app worker && sleep 8 && docker compose ps --format '{{.Service}} {{.State}}'"
say "done. Now run: deploy/verify_live.sh"
