#!/usr/bin/env bash
# Uma rodada de harvest na Fly (volume /data). Execute via:
#   fly ssh console -a oficio-claro-bauru -C "cd /app && bash scripts/fly_harvest_cycle.sh"
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DISCOVER=0
FROM_YEAR="$(date +%Y)"
TO_YEAR="$(date +%Y)"
MAX=120
DELAY=0.4
REINDEX=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --discover) DISCOVER=1; shift ;;
    --from-year) FROM_YEAR="$2"; shift 2 ;;
    --to-year) TO_YEAR="$2"; shift 2 ;;
    --max) MAX="$2"; shift 2 ;;
    --delay) DELAY="$2"; shift 2 ;;
    --reindex) REINDEX=1; shift ;;
    *) echo "Opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

DATA_ROOT="${OFICIO_DATA_ROOT:-${DATA_DIR:-/data}}"
LOG_DIR="${DATA_ROOT}/catalog/harvest_log"
mkdir -p "$LOG_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="${LOG_DIR}/cycle_${STAMP}.json"

report() {
  python3 - <<'PY' "$LOG" "${DISCOVER_REPORT:-{}}" "${DOWNLOAD_REPORT:-{}}"
import json, sys
from datetime import datetime, timezone
path, discover, download = sys.argv[1], sys.argv[2], sys.argv[3]
payload = {
    "at": datetime.now(timezone.utc).isoformat(),
    "discover": json.loads(discover) if discover.startswith("{") else {},
    "download": json.loads(download) if download.startswith("{") else {},
}
with open(path, "w", encoding="utf-8") as fh:
    json.dump(payload, fh, ensure_ascii=False, indent=2)
print(path)
PY
}

DISCOVER_REPORT="{}"
if [[ "$DISCOVER" -eq 1 ]]; then
  DISCOVER_REPORT="$(python3 scripts/harvest_dom.py --discover \
    --from-year "$FROM_YEAR" --to-year "$TO_YEAR" --https-first 2>/dev/null | tail -1)"
  echo "$DISCOVER_REPORT"
fi

DOWNLOAD_REPORT="$(python3 scripts/harvest_dom.py --download --max "$MAX" --delay "$DELAY" 2>/dev/null | tail -1)"
echo "$DOWNLOAD_REPORT"

python3 scripts/harvest_dom.py --write-merged-sources
report

if [[ "$REINDEX" -eq 1 ]]; then
  bash scripts/reindex_fly_incremental.sh
fi