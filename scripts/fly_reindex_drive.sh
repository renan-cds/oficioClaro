#!/usr/bin/env bash
# Driver síncrono: um SSH por boot Fly (~5 min trial). Sem concorrência.
set -euo pipefail
PIDFILE=/tmp/fly_reindex_drive.pid
[ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null && exit 0
echo $$ >"$PIDFILE"
trap 'rm -f "$PIDFILE"' EXIT

APP=oficio-claro-bauru
MID=8ed966eb725628
B64=$(base64 -w0 "$(dirname "$0")/reindex_fly_incremental.sh")
BATCH=5
LOG=/tmp/fly_reindex_drive.log
exec >>"$LOG" 2>&1
echo "drive sync start $(date -Is)"

for round in $(seq 1 450); do
  echo "=== round $round $(date -Is) ==="
  flyctl machine start "$MID" -a "$APP" 2>/dev/null || true
  sleep 20
  MODE="REINDEX_BATCH=$BATCH SKIP_INDEX=1"
  if (( round % 14 == 0 )); then
    MODE="INDEX_ONLY=1"
  fi
  if OUT=$(flyctl ssh console -a "$APP" -C "bash -lc 'echo $B64 | base64 -d > /tmp/r.sh && chmod +x /tmp/r.sh && $MODE /tmp/r.sh && tail -5 /data/reindex_incremental.log'" 2>&1); then
    echo "$OUT"
    if echo "$OUT" | grep -q "fim completo"; then
      echo "DRIVE DONE"
      exit 0
    fi
  else
    echo "ssh_fail $(echo "$OUT" | tail -2)"
  fi
  sleep 70
done