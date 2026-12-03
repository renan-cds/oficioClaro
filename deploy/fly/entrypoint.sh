#!/bin/bash
set -euo pipefail
DATA="${OFICIO_DATA_DIR:-/data}"
mkdir -p "$DATA/raw" "$DATA/index" "$DATA/extracted" "$DATA/processed"

if [ ! -f "$DATA/index/oficio_claro.db" ]; then
  echo "Inicializando volume vazio a partir do índice embutido…"
  cp -a /app/data/. "$DATA/" || true
  if [ ! -f "$DATA/index/oficio_claro.db" ]; then
    OFICIO_DATA_DIR=/app/data /usr/local/bin/python /app/scripts/run_pipeline.py \
      --use-fixtures --skip-discovery --demo-static-export || true
    cp -a /app/data/. "$DATA/"
  fi
fi

exec /usr/local/bin/uvicorn backend.api.main:app --host 0.0.0.0 --port "${PORT:-8080}"