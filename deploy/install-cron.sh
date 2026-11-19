#!/usr/bin/env bash
# Installs the two scheduled jobs for the current user: a database backup at 02:15 every night and the monitor every 5 minutes.
# Safe to run twice: it replaces its own two lines and leaves any other cron lines alone.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
chmod +x "$ROOT/deploy/backup.sh" "$ROOT/deploy/monitor.sh" "$ROOT/deploy/restore.sh"
TMP="$(mktemp)"
(crontab -l 2>/dev/null | grep -v '# clipify-managed' || true) > "$TMP"
{
  echo "15 2 * * * $ROOT/deploy/backup.sh >> \$HOME/clipify-backup.log 2>&1 # clipify-managed"
  echo "*/5 * * * * $ROOT/deploy/monitor.sh # clipify-managed"
} >> "$TMP"
crontab "$TMP"; rm -f "$TMP"
echo "installed:"; crontab -l | grep clipify-managed
echo "Optional: put ALERT_WEBHOOK_URL=... in ~/.clipify-monitor.env to be told when something breaks."
