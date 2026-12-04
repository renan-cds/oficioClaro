#!/usr/bin/env bash
# Roda na VM do agente: lotes incrementais na Fly (conta trial ~5 min por boot).
set -euo pipefail

PIDFILE=/tmp/fly_reindex_loop.pid
if [ -f "$PIDFILE" ]; then
  OLD=$(cat "$PIDFILE" 2>/dev/null || true)
  if [ -n "$OLD" ] && kill -0 "$OLD" 2>/dev/null; then
    echo "fly_reindex_loop já em execução (pid $OLD); saindo."
    exit 0
  fi
fi
echo $$ >"$PIDFILE"
trap 'rm -f "$PIDFILE"' EXIT

LOCK=/tmp/fly_reindex_loop.lock
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "fly_reindex_loop flock ocupado; saindo."
  exit 0
fi

B64=$(base64 -w0 "$(dirname "$0")/reindex_fly_incremental.sh")
APP=oficio-claro-bauru
MID=8ed966eb725628
BATCH="${REINDEX_BATCH:-8}"
INDEX_EVERY="${REINDEX_INDEX_EVERY:-12}"
MAX_ROUNDS="${REINDEX_MAX_ROUNDS:-300}"
LOG=/tmp/fly_reindex_loop.log
STATUS=/tmp/fly_reindex_status.txt

exec >>"$LOG" 2>&1
echo "loop start $(date -Is) batch=$BATCH index_every=$INDEX_EVERY max=$MAX_ROUNDS"

_poll_extracted() {
  flyctl ssh console -a "$APP" -C 'bash -lc "ls /data/extracted/*.json 2>/dev/null | wc -l"' 2>/dev/null | tail -1 || echo "?"
}

for round in $(seq 1 "$MAX_ROUNDS"); do
  echo "=== ROUND $round/$(date -Is) ==="
  flyctl machine start "$MID" -a "$APP" 2>/dev/null || true
  sleep 24

  MODE="extract"
  SKIP_IDX=1
  if (( round % INDEX_EVERY == 0 )); then
    MODE="index"
  fi

  if [ "$MODE" = "index" ]; then
    REMOTE_CMD="INDEX_ONLY=1 /tmp/reindex_fly_incremental.sh"
  else
    REMOTE_CMD="REINDEX_BATCH=$BATCH SKIP_INDEX=$SKIP_IDX /tmp/reindex_fly_incremental.sh"
  fi

  if OUT=$(flyctl ssh console -a "$APP" -C "bash -lc 'echo $B64 | base64 -d > /tmp/reindex_fly_incremental.sh && chmod +x /tmp/reindex_fly_incremental.sh && $REMOTE_CMD && tail -8 /data/reindex_incremental.log'" 2>&1); then
    echo "$OUT"
    EXT=$(echo "$OUT" | sed -n 's/.*extracted_files= *//p' | tail -1)
    echo "round=$round mode=$MODE extracted=${EXT:-?} at=$(date -Is)" >"$STATUS"
    if echo "$OUT" | grep -q "fim completo"; then
      echo "ALL DONE round $round (pipeline completo)"
      _poll_extracted | tee -a "$LOG"
      exit 0
    fi
    if echo "$OUT" | grep -q '"this_batch": 0'; then
      echo "ALL DONE round $round (sem pendentes)"
      exit 0
    fi
    sleep 20
  else
    echo "ssh_fail round $round mode=$MODE: $(echo "$OUT" | tail -3)"
    EXT=$(_poll_extracted)
    echo "round=$round ssh_fail extracted=$EXT at=$(date -Is)" >"$STATUS"
    sleep 75
  fi
done

echo "max rounds reached $(date -Is)"
_poll_extracted | tee -a "$LOG"