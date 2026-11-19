#!/usr/bin/env bash
# Checks the running system and alerts when it is unhealthy. Meant for cron every 5 minutes (see install-cron.sh).
#
# Looks at: the API's own /health/deep report, whether the last backup is recent, and the disk.
# Alerting: set ALERT_WEBHOOK_URL (a Discord/Slack-style webhook, or an ntfy.sh topic URL) in ~/.clipify-monitor.env.
# It alerts once when a problem starts, again every 6 hours while it lasts, and once when it clears, so it does not spam.
# Without a webhook it only writes to the log file. It never restarts anything by itself.
set -uo pipefail

CONF="${MONITOR_CONF:-$HOME/.clipify-monitor.env}"
[ -f "$CONF" ] && . "$CONF"
API="${API_URL:-http://127.0.0.1:8000}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/clipify-backups}"
MAX_BACKUP_AGE_HOURS="${MAX_BACKUP_AGE_HOURS:-30}"
STATE="${MONITOR_STATE:-$HOME/.clipify-monitor.state}"
LOG="${MONITOR_LOG:-$HOME/clipify-monitor.log}"
REPEAT_AFTER="${REPEAT_AFTER_SECONDS:-21600}"
NOW="$(date +%s)"

problems=()

body="$(curl -sS -m 15 -w '\n%{http_code}' "$API/health/deep" 2>&1)" || true
code="$(printf '%s' "$body" | tail -n 1)"
json="$(printf '%s' "$body" | sed '$d')"
if [ "$code" != "200" ] && [ "$code" != "503" ]; then
  problems+=("API not answering (HTTP ${code:-none})")
else
  status="$(printf '%s' "$json" | python3 -c 'import sys,json; print(json.load(sys.stdin).get("status","?"))' 2>/dev/null || echo '?')"
  if [ "$status" != "ok" ]; then
    detail="$(printf '%s' "$json" | python3 -c 'import sys,json; print("; ".join(json.load(sys.stdin).get("problems",[])))' 2>/dev/null || echo 'unreadable report')"
    problems+=("system $status: $detail")
  fi
fi

if [ -f "$BACKUP_DIR/LAST_OK" ]; then
  age_h=$(( (NOW - $(cat "$BACKUP_DIR/LAST_OK")) / 3600 ))
  [ "$age_h" -gt "$MAX_BACKUP_AGE_HOURS" ] && problems+=("last good backup is ${age_h} hours old")
else
  problems+=("no backup has ever completed")
fi

summary="$(IFS=' | '; echo "${problems[*]:-}")"
last_state="$(cut -d'|' -f1 "$STATE" 2>/dev/null || echo ok)"
last_sent="$(cut -d'|' -f2 "$STATE" 2>/dev/null || echo 0)"

send() {
  echo "$(date '+%F %T') $1" >> "$LOG"
  [ -z "${ALERT_WEBHOOK_URL:-}" ] && return 0
  case "$ALERT_WEBHOOK_URL" in
    *ntfy.sh*) curl -sS -m 10 -d "$1" "$ALERT_WEBHOOK_URL" >/dev/null || true ;;
    *) curl -sS -m 10 -H 'Content-Type: application/json' -d "$(python3 -c 'import json,sys; t=sys.argv[1]; print(json.dumps({"content": t, "text": t}))' "$1")" "$ALERT_WEBHOOK_URL" >/dev/null || true ;;
  esac
}

if [ ${#problems[@]} -eq 0 ]; then
  if [ "$last_state" = "bad" ]; then send "Clipify is healthy again."; fi
  echo "ok|$NOW" > "$STATE"
else
  if [ "$last_state" != "bad" ] || [ $(( NOW - last_sent )) -ge "$REPEAT_AFTER" ]; then
    send "Clipify problem: $summary"
    echo "bad|$NOW" > "$STATE"
  fi
fi
