#!/usr/bin/env bash
# Checks the live site from outside, the way a browser sees it. No login needed; prints PASS / FAIL for each check.
#
#   SITE=https://65.2.157.71.nip.io deploy/verify_live.sh
#
# What it can NOT check from here (needs a signed-in browser): that the live progress WebSocket stays connected during a real render,
# that the phone app installs, and that a render with sound effects sounds right. Those are listed at the end.
set -uo pipefail
SITE="${SITE:-https://65.2.157.71.nip.io}"
pass=0; fail=0
ok()  { pass=$((pass+1)); printf '  PASS %s\n' "$1"; }
bad() { fail=$((fail+1)); printf '  FAIL %s\n' "$1"; }
code() { curl -s -o /dev/null -m 15 -w '%{http_code}' "$@"; }

echo "site: $SITE"
[ "$(code "$SITE/")" = 200 ] && ok "the website opens" || bad "the website opens"
[ "$(code "$SITE/manifest.webmanifest")" = 200 ] && ok "phone-app manifest is served" || bad "phone-app manifest is served"
[ "$(code "$SITE/sw.js")" = 200 ] && ok "service worker is served" || bad "service worker is served"
[ "$(code "$SITE/icons/icon-512.png")" = 200 ] && ok "app icon is served" || bad "app icon is served"
curl -s -m 15 "$SITE/" | grep -q 'manifest' && ok "page links the manifest" || bad "page links the manifest"

body="$(curl -s -m 15 -H 'Accept: application/json' "$SITE/health")"
echo "$body" | grep -q '"status"' && ok "API answers through nginx (/health)" || bad "API answers through nginx (/health)"

# The monitor's own endpoint is local-only by design (port 8000 is closed): check through nginx with the JSON header.
deep="$(curl -s -m 25 -H 'Accept: application/json' "$SITE/health/deep")"
echo "$deep" | grep -q '"status": *"ok"' && ok "deep health: ok" || { bad "deep health is not ok: $(echo "$deep" | head -c 300)"; }

[ "$(code -H 'Accept: application/json' "$SITE/templates")" = 401 ] && ok "a protected route refuses a visitor with no login (401)" || bad "a protected route refuses a visitor with no login (401)"

# WebSocket: ask to upgrade. 101 = upgraded; 4xx from the API (auth refused) also proves nginx passed it on; the website page (200) means it did not.
ws="$(curl -s -o /dev/null -m 10 -w '%{http_code}' -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' "$SITE/ws/pipeline/00000000-0000-0000-0000-000000000000")"
case "$ws" in
  101|400|401|403|404|422) ok "WebSocket request reaches the API, not the website page (HTTP $ws)" ;;
  *) bad "WebSocket request did not reach the API (HTTP $ws): nginx has no /ws/ block yet" ;;
esac

# Port 8000 must be closed from outside.
host="$(echo "$SITE" | sed -E 's#https?://##; s#/.*##; s#:[0-9]+$##')"
if curl -s -m 6 -o /dev/null "http://$host:8000/" 2>/dev/null; then bad "port 8000 is still open to the internet"; else ok "port 8000 is closed to the internet"; fi
for p in 5432 6379 9000 9001; do
  if (exec 3<>"/dev/tcp/$host/$p") 2>/dev/null; then bad "port $p is reachable from the internet"; else ok "port $p is closed to the internet"; fi
done

echo; echo "$pass passed, $fail failed"
cat <<'TXT'

Still to check by hand in a signed-in browser:
  1. Video page: start a render and watch DevTools > Network > WS for a ws/pipeline/... connection with status 101.
  2. Open the site on a phone: Android shows an install button in Settings; iPhone: Share > Add to Home Screen.
  3. Render a video with a sound effect chosen; play it back and listen.
  4. Analytics: compare a published video's numbers with YouTube Studio.
TXT
[ "$fail" -eq 0 ]
