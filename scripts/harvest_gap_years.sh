#!/usr/bin/env bash
# Fecha lacunas 2022–2025: descoberta + download + merge (sem reindex automático).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

exec bash scripts/fly_harvest_cycle.sh \
  --discover \
  --from-year 2022 \
  --to-year 2025 \
  --max "${1:-200}" \
  --delay 0.45