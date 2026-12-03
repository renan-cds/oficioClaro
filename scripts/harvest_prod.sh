#!/usr/bin/env bash
# Coleta DOM 2017+ na rede que alcança o portal PMB (rodar na sua máquina/VPS BR).
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/harvest_dom.py --discover --from-year 2017 --to-year "$(date +%Y)" --download
python scripts/run_pipeline.py --skip-download
./scripts/smoke_api.sh "${1:-http://127.0.0.1:8000}"
echo "Harvest + índice concluídos."