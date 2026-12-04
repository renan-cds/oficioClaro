#!/usr/bin/env bash
# Roda na VM do agente: lotes incrementais na Fly (conta trial ~5 min por boot).
set -euo pipefail
B64=$(base64 -w0 "$(dirname "$0")/reindex_fly_incremental.sh")
APP=oficio-claro-bauru
MID=8ed966eb725628
BATCH="${REINDEX_BATCH:-8}"
MAX_ROUNDS="${REINDEX_MAX_ROUNDS:-40}"
LOG=/tmp/fly_reindex_loop.log

exec >>"$LOG" 2>&1
echo "loop start $(date -Is) batch=$BATCH max=$MAX_ROUNDS"

for round in $(seq 1 "$MAX_ROUNDS"); do
  echo "=== ROUND $round $(date -Is) ==="
  flyctl machine start "$MID" -a "$APP" || true
  sleep 22
  if OUT=$(flyctl ssh console -a "$APP" -C "bash -lc 'echo $B64 | base64 -d > /tmp/reindex_fly_incremental.sh && chmod +x /tmp/reindex_fly_incremental.sh && REINDEX_BATCH=$BATCH /tmp/reindex_fly_incremental.sh && tail -6 /data/reindex_incremental.log'" 2>&1); then
    echo "$OUT"
    if echo "$OUT" | grep -q "fim completo"; then
      echo "ALL DONE round $round"
      exit 0
    fi
    if echo "$OUT" | grep -q '"this_batch": 0'; then
      echo "ALL DONE no pending round $round"
      exit 0
    fi
    sleep 10
  else
    echo "ssh_fail round $round: $OUT"
    sleep 120
  fi
done

echo "max rounds reached $(date -Is)"