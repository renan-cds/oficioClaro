#!/usr/bin/env bash
# Rodadas de reindex na Fly (VM com flyctl logado). Repete até 30 lotes ou pendência zero.
set -euo pipefail
export PATH="${HOME}/.fly/bin:${PATH}"
MACHINE="${FLY_MACHINE:-8ed966eb725628}"
APP="${FLY_APP:-oficio-claro-bauru}"
ROUNDS="${REINDEX_ROUNDS:-30}"

round=0
while [ "$round" -lt "$ROUNDS" ]; do
  round=$((round + 1))
  echo "===== round $round/$ROUNDS $(date -Is) ====="
  flyctl machine start "$MACHINE" -a "$APP" 2>/dev/null || true
  sleep 10
  curl -sS --max-time 8 "https://${APP}.fly.dev/api/health" >/dev/null || true
  if ! flyctl machine exec "$MACHINE" -a "$APP" --timeout 600 \
    'sh -lc "cd /app && OFICIO_DATA_DIR=/data REINDEX_BATCH=8 SKIP_INDEX=1 bash scripts/reindex_fly_incremental.sh"'; then
    echo "exec_fail — aguardando Fly API/SSH"
    sleep 60
    continue
  fi
  flyctl ssh console -a "$APP" -C \
    'sh -lc "ls /data/extracted/*.json 2>/dev/null | wc -l"' 2>/dev/null || sleep 30
  sleep 8
done

echo "===== INDEX_ONLY final ====="
flyctl machine start "$MACHINE" -a "$APP" 2>/dev/null || true
sleep 10
flyctl machine exec "$MACHINE" -a "$APP" --timeout 600 \
  'sh -lc "cd /app && OFICIO_DATA_DIR=/data INDEX_ONLY=1 bash scripts/reindex_fly_incremental.sh"' || true
echo "daemon_done $(date -Is)"