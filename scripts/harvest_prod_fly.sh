#!/usr/bin/env bash
# Harvest na máquina Fly (volume /data). Rode via:
#   fly ssh console -a oficio-claro-bauru -C 'bash /app/scripts/harvest_prod_fly.sh'
set -euo pipefail
cd /app
export OFICIO_DATA_DIR="${OFICIO_DATA_DIR:-/data}"
FROM_YEAR="${HARVEST_FROM_YEAR:-2017}"
TO_YEAR="${HARVEST_TO_YEAR:-$(date +%Y)}"
BATCH_MAX="${HARVEST_BATCH_MAX:-25}"
BATCHES="${HARVEST_BATCHES:-12}"
SMOKE_URL="${HARVEST_SMOKE_URL:-http://127.0.0.1:8080}"
LOG="${OFICIO_DATA_DIR}/harvest_prod.log"

exec > >(tee -a "$LOG") 2>&1
echo "=== harvest_prod_fly $(date -Is) FROM=$FROM_YEAR TO=$TO_YEAR ==="

if [ "${SKIP_GOLDEN_DOWNLOAD:-0}" != "1" ]; then
  echo ">> Garantir PDFs caso-ouro (sources.json)…"
  python scripts/run_pipeline.py --skip-discovery --force-download || true
else
  echo ">> Download caso-ouro ignorado (SKIP_GOLDEN_DOWNLOAD=1)"
fi

if [ "${SKIP_DISCOVER:-0}" != "1" ]; then
  echo ">> Descoberta DOM $FROM_YEAR..$TO_YEAR"
  python scripts/harvest_dom.py --discover --from-year "$FROM_YEAR" --to-year "$TO_YEAR"
else
  echo ">> Descoberta ignorada (SKIP_DISCOVER=1)"
fi

for n in $(seq 1 "$BATCHES"); do
  echo ">> Download lote $n/$BATCHES (max $BATCH_MAX PDFs)"
  python scripts/harvest_dom.py --download --max "$BATCH_MAX" --delay 0.35 || {
    echo "WARN: lote $n falhou (memória/rede); seguindo…"
  }
  sleep 2
done

MERGED_SOURCES="${OFICIO_DATA_DIR}/sources_merged.json"
python scripts/harvest_dom.py --write-merged-sources || true

echo ">> Pipeline (índice em $OFICIO_DATA_DIR)"
if [ -f "$MERGED_SOURCES" ]; then
  python scripts/run_pipeline.py --skip-download --skip-discovery --sources "$MERGED_SOURCES"
else
  python scripts/run_pipeline.py --skip-download --skip-discovery
fi

echo ">> Smoke"
./scripts/smoke_api.sh "$SMOKE_URL"

python -c "import json; from pathlib import Path; q=json.loads((Path('$OFICIO_DATA_DIR/processed/quality_report.json')).read_text()); print('acceptance=', q.get('acceptance'))"
echo "=== fim $(date -Is) ==="