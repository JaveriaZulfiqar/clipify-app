#!/usr/bin/env bash
# Restores a database backup made by backup.sh. THIS REPLACES THE CURRENT DATABASE.
#
#   deploy/restore.sh ~/clipify-backups/db-20261120-020000.sql.gz
#
# It stops the app and worker, drops and recreates the database, loads the file, then starts them again.
set -euo pipefail
FILE="${1:-}"
[ -n "$FILE" ] && [ -f "$FILE" ] || { echo "usage: $0 <backup .sql.gz>" >&2; exit 2; }
gzip -t "$FILE" || { echo "that file is not a valid gzip" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_USER="${POSTGRES_USER:-clipify}"; DB_NAME="${POSTGRES_DB:-clipify}"
cd "$ROOT"
echo "This will REPLACE the database '$DB_NAME' with $FILE."
read -r -p "Type the word restore to continue: " answer
[ "$answer" = "restore" ] || { echo "cancelled"; exit 1; }
docker compose stop app worker
docker compose exec -T postgres psql -U "$DB_USER" -d postgres -c "DROP DATABASE IF EXISTS \"$DB_NAME\" WITH (FORCE);"
docker compose exec -T postgres psql -U "$DB_USER" -d postgres -c "CREATE DATABASE \"$DB_NAME\";"
gzip -dc "$FILE" | docker compose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1 -q
docker compose up -d app worker
echo "restored"
