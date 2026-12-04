#!/usr/bin/env bash
# Garante um único loop e verifica conclusão no volume Fly.
set -euo pipefail
APP=oficio-claro-bauru
LOG=/tmp/fly_reindex_monitor.log
exec >>"$LOG" 2>&1

if ! pgrep -f '/workspace/scripts/fly_reindex_loop.sh' >/dev/null 2>&1; then
  tmux -f /exec-daemon/tmux.portal.conf kill-session -t fly-reindex-loop 2>/dev/null || true
  tmux -f /exec-daemon/tmux.portal.conf new-session -d -s fly-reindex-loop -c /workspace \
    -- /workspace/scripts/fly_reindex_loop.sh
  echo "loop (re)started $(date -Is)"
fi

while true; do
  if grep -q "ALL DONE" /tmp/fly_reindex_loop.log 2>/dev/null; then
    echo "monitor: ALL DONE in loop log $(date -Is)"
    exit 0
  fi
  flyctl machine start 8ed966eb725628 -a "$APP" >/dev/null 2>&1 || true
  sleep 8
  if OUT=$(flyctl ssh console -a "$APP" -C 'bash -lc "grep -q \"fim completo\" /data/reindex_incremental.log && echo FIM_COMPLETO; ls /data/extracted/*.json 2>/dev/null | wc -l"' 2>&1); then
    echo "$(date -Is) $OUT"
    if echo "$OUT" | grep -q FIM_COMPLETO; then
      echo "monitor: fim completo on volume"
      exit 0
    fi
  else
    echo "$(date -Is) ssh check failed"
  fi
  sleep 120
done