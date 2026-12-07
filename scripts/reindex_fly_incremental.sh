#!/usr/bin/env bash
# Reindexa PDFs já em data/raw (ou /data/raw na Fly), pulando download.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SOURCES="${OFICIO_SOURCES:-data/sources_merged.json}"
if [[ ! -f "$SOURCES" ]]; then
  python3 scripts/harvest_dom.py --write-merged-sources
fi

python3 scripts/run_pipeline.py \
  --skip-download \
  --skip-discovery \
  --sources "$SOURCES" \
  --demo-static-export

echo "reindex_ok sources=$SOURCES"