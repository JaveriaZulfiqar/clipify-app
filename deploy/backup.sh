#!/usr/bin/env bash
# Nightly backup of the Clipify database (and, if asked, the stored files).
#
#   ~/clipify/deploy/backup.sh            run from anywhere; it finds the compose project from its own location
#
# What it keeps:  <BACKUP_DIR>/db-YYYYmmdd-HHMMSS.sql.gz   (the newest KEEP files; default 7)
# Optional:       BACKUP_INCLUDE_FILES=1   also tar the MinIO volume (videos, audio, thumbnails). Large: check the disk first.
#                 BACKUP_S3_URI=s3://bucket/prefix   also copy the dump there with the AWS CLI (a second place, off this disk)
# A backup that is empty or not a valid gzip is deleted and the script exits non-zero, so a cron wrapper can alert on it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$HOME/clipify-backups}"
KEEP="${KEEP:-7}"
DB_USER="${POSTGRES_USER:-clipify}"
DB_NAME="${POSTGRES_DB:-clipify}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/db-$STAMP.sql.gz"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
cd "$ROOT"

echo "[backup] dumping database to $OUT"
if ! docker compose exec -T postgres pg_dump -U "$DB_USER" --no-owner "$DB_NAME" | gzip > "$OUT"; then
  rm -f "$OUT"; echo "[backup] FAILED: pg_dump did not finish" >&2; exit 1
fi
# an empty dump or a damaged file is worse than no file: it looks like a backup and is not
if [ ! -s "$OUT" ] || ! gzip -t "$OUT" 2>/dev/null || [ "$(gzip -dc "$OUT" | head -c 200 | wc -c)" -lt 50 ]; then
  rm -f "$OUT"; echo "[backup] FAILED: the dump is empty or damaged" >&2; exit 1
fi
chmod 600 "$OUT"
echo "[backup] ok: $(du -h "$OUT" | cut -f1)"

if [ "${BACKUP_INCLUDE_FILES:-0}" = "1" ]; then
  FILES="$BACKUP_DIR/files-$STAMP.tar.gz"
  echo "[backup] archiving stored files to $FILES"
  VOL="$(basename "$ROOT")_clipify_minio_data"
  docker run --rm -v "$VOL":/data:ro alpine tar -czf - -C /data . > "$FILES" || { rm -f "$FILES"; echo "[backup] FAILED: files archive" >&2; exit 1; }
  chmod 600 "$FILES"
fi

if [ -n "${BACKUP_S3_URI:-}" ]; then
  if command -v aws >/dev/null 2>&1; then
    aws s3 cp "$OUT" "${BACKUP_S3_URI%/}/" --only-show-errors && echo "[backup] copied to $BACKUP_S3_URI" \
      || echo "[backup] WARNING: the off-site copy failed (the local backup is fine)" >&2
  else
    echo "[backup] WARNING: BACKUP_S3_URI is set but the AWS CLI is not installed" >&2
  fi
fi

# keep the newest KEEP of each kind
for pattern in 'db-*.sql.gz' 'files-*.tar.gz'; do
  { ls -1t "$BACKUP_DIR"/$pattern 2>/dev/null || true; } | tail -n +"$((KEEP + 1))" | while read -r old; do rm -f "$old"; echo "[backup] removed old $(basename "$old")"; done
done
date +%s > "$BACKUP_DIR/LAST_OK"
