#!/usr/bin/env bash
# Tests backup.sh and monitor.sh with stand-in `docker` and `curl` programs (no Docker or network needed):  bash deploy/tests/test_scripts.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY="$(dirname "$HERE")"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok   $1"; }
bad() { fail=$((fail+1)); echo "  FAIL $1"; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

mkdir -p "$T/bin" "$T/home"
# ---- stand-in docker: `docker compose exec -T postgres pg_dump ...` prints what $FAKE_DUMP says
cat > "$T/bin/docker" <<'SH'
#!/usr/bin/env bash
if [ "$1" = compose ] && [ "$3" = "-T" ] || [[ "$*" == *pg_dump* ]]; then
  case "${FAKE_DUMP:-good}" in
    good)  for i in $(seq 1 20); do echo "INSERT INTO t VALUES ($i, 'row number $i of the fake dump');"; done ;;
    empty) ;;
    fail)  exit 3 ;;
  esac
fi
SH
chmod +x "$T/bin/docker"
# ---- stand-in curl: logs webhook posts; answers the health URL from $FAKE_HEALTH
cat > "$T/bin/curl" <<'SH'
#!/usr/bin/env bash
args="$*"
if [[ "$args" == *"/health/deep"* ]]; then
  case "${FAKE_HEALTH:-ok}" in
    ok)       printf '{"status":"ok","problems":[]}\n200' ;;
    degraded) printf '{"status":"degraded","problems":["worker: no worker answered"]}\n200' ;;
    down)     printf '{"status":"down","problems":["redis: refused"]}\n503' ;;
    none)     printf '\n000' ;;
  esac
else
  echo "$args" >> "$WEBHOOK_LOG"
fi
SH
chmod +x "$T/bin/curl"
export PATH="$T/bin:$PATH" HOME="$T/home"

echo "backup.sh"
export BACKUP_DIR="$T/backups" KEEP=3
for d in 20260101-000000 20260102-000000 20260103-000000 20260104-000000 20260105-000000; do mkdir -p "$BACKUP_DIR"; echo old | gzip > "$BACKUP_DIR/db-$d.sql.gz"; done
FAKE_DUMP=good bash "$DEPLOY/backup.sh" >/dev/null 2>&1; code=$?
check "a good dump succeeds" "[ $code -eq 0 ]"
check "the new file exists and is valid gzip" "ls $BACKUP_DIR/db-2026*-*.sql.gz | grep -v 'db-2026010' >/dev/null && gzip -t \$(ls -1t $BACKUP_DIR/db-*.sql.gz | head -1)"
check "only the newest 3 are kept" "[ \$(ls $BACKUP_DIR/db-*.sql.gz | wc -l) -eq 3 ]"
check "the newest is the one just made" "gzip -dc \$(ls -1t $BACKUP_DIR/db-*.sql.gz | head -1) | grep -q 'fake dump'"
check "LAST_OK was written" "[ -s $BACKUP_DIR/LAST_OK ]"
check "backup files are private (600)" "[ \$(stat -f %Lp \$(ls -1t $BACKUP_DIR/db-*.sql.gz | head -1) 2>/dev/null || stat -c %a \$(ls -1t $BACKUP_DIR/db-*.sql.gz | head -1)) = 600 ]"
before=$(ls "$BACKUP_DIR" | wc -l); rm -f "$BACKUP_DIR/LAST_OK"
FAKE_DUMP=empty bash "$DEPLOY/backup.sh" >/dev/null 2>&1; code=$?
check "an empty dump fails" "[ $code -ne 0 ]"
check "an empty dump leaves no file behind and does not update LAST_OK" "[ \$(ls $BACKUP_DIR | wc -l) -eq $((before-1)) ] && [ ! -e $BACKUP_DIR/LAST_OK ]"
FAKE_DUMP=fail bash "$DEPLOY/backup.sh" >/dev/null 2>&1; code=$?
check "a failing pg_dump fails" "[ $code -ne 0 ]"

echo "monitor.sh"
export WEBHOOK_LOG="$T/webhook.log" ALERT_WEBHOOK_URL="https://hooks.example/x" MONITOR_STATE="$T/state" MONITOR_LOG="$T/mon.log" BACKUP_DIR="$T/backups" MONITOR_CONF=/nonexistent
date +%s > "$BACKUP_DIR/LAST_OK"
FAKE_HEALTH=ok bash "$DEPLOY/monitor.sh"
check "healthy: no alert" "[ ! -e $WEBHOOK_LOG ]"
FAKE_HEALTH=degraded bash "$DEPLOY/monitor.sh"
check "a problem sends one alert naming it" "[ \$(wc -l < $WEBHOOK_LOG) -eq 1 ] && grep -q 'no worker answered' $WEBHOOK_LOG"
FAKE_HEALTH=degraded bash "$DEPLOY/monitor.sh"
check "the same problem does not alert again at once" "[ \$(wc -l < $WEBHOOK_LOG) -eq 1 ]"
FAKE_HEALTH=ok bash "$DEPLOY/monitor.sh"
check "recovery sends one 'healthy again'" "[ \$(wc -l < $WEBHOOK_LOG) -eq 2 ] && tail -1 $WEBHOOK_LOG | grep -q 'healthy again'"
FAKE_HEALTH=none bash "$DEPLOY/monitor.sh"
check "an API that does not answer is a problem" "tail -1 $WEBHOOK_LOG | grep -q 'not answering'"
FAKE_HEALTH=ok; echo $(( $(date +%s) - 40*3600 )) > "$BACKUP_DIR/LAST_OK"; echo "ok|0" > "$MONITOR_STATE"
FAKE_HEALTH=ok bash "$DEPLOY/monitor.sh"
check "a stale backup is a problem" "tail -1 $WEBHOOK_LOG | grep -q 'backup is 40 hours old'"
rm -f "$BACKUP_DIR/LAST_OK"; echo "ok|0" > "$MONITOR_STATE"
FAKE_HEALTH=ok bash "$DEPLOY/monitor.sh"
check "no backup at all is a problem" "tail -1 $WEBHOOK_LOG | grep -q 'no backup has ever completed'"
unset ALERT_WEBHOOK_URL; rm -f "$WEBHOOK_LOG"; echo "ok|0" > "$MONITOR_STATE"
FAKE_HEALTH=down bash "$DEPLOY/monitor.sh"
check "without a webhook it only writes the log" "[ ! -e $WEBHOOK_LOG ] && grep -q 'redis: refused' $MONITOR_LOG"

echo; echo "$pass passed, $fail failed"; [ "$fail" -eq 0 ]
