#!/usr/bin/env bash
# Espelha o profile fly-harvest: fill_gap_years + 12 rodadas reindex + identifiers.
set -euo pipefail
APP="${FLY_APP:-oficio-claro-bauru}"
MACHINE="${FLY_MACHINE:-8ed966eb725628}"
MAX_DL="${MAX_DOWNLOAD:-250}"
ROUNDS="${REINDEX_ROUNDS:-12}"
LOG="${HARVEST_RUN_LOG:-/tmp/oficio_fly_harvest_run.log}"

exec > >(tee -a "$LOG") 2>&1
echo "=== harvest profile $(date -Is) max=$MAX_DL rounds=$ROUNDS ==="

flyctl machine start "$MACHINE" -a "$APP" || true
sleep 8

echo ">> deploy"
flyctl deploy --remote-only --ha=false -a "$APP"

echo ">> lacunas 2022-2025"
flyctl ssh console -a "$APP" -C \
  "sh -lc 'cd /app && OFICIO_DATA_DIR=/data bash scripts/harvest_gap_years.sh ${MAX_DL}'" \
  || echo "WARN: harvest_gap_years falhou"

echo ">> merged sources"
flyctl ssh console -a "$APP" -C \
  "sh -lc 'cd /app && OFICIO_DATA_DIR=/data python scripts/harvest_dom.py --write-merged-sources'"

for round in $(seq 1 "$ROUNDS"); do
  echo ">> reindex rodada $round/$ROUNDS"
  flyctl machine start "$MACHINE" -a "$APP" || true
  sleep 10
  flyctl machine exec "$MACHINE" -a "$APP" --timeout 600 \
    "sh -lc 'cd /app && OFICIO_DATA_DIR=/data bash scripts/reindex_fly_incremental.sh'" \
    || echo "WARN: rodada $round timeout"
done

echo ">> identifiers"
flyctl machine exec "$MACHINE" -a "$APP" --timeout 600 \
  "sh -lc 'cd /app && OFICIO_DATA_DIR=/data IDENTIFIERS_ONLY=1 bash scripts/reindex_fly_incremental.sh'" \
  || echo "WARN: identifiers falhou"

flyctl ssh console -a "$APP" -C \
  'sh -lc "echo pdfs=$(find /data/raw -name \"*.pdf\" | wc -l); echo extracted=$(ls /data/extracted/*.json 2>/dev/null | wc -l); tail -5 /data/reindex_incremental.log 2>/dev/null"' \
  || true

echo "=== fim $(date -Is) ==="