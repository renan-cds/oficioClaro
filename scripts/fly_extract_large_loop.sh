#!/usr/bin/env bash
# Extrai os PDFs listados em /data/skipped_large_pdfs.json (ou IDs fixos) em boots Fly.
set -euo pipefail
APP=oficio-claro-bauru
MID=8ed966eb725628
PAGES="${LARGE_PAGES_PER_RUN:-40}"
MAX_ROUNDS="${LARGE_MAX_ROUNDS:-200}"
LOG=/tmp/fly_extract_large.log
B64_EXTRACT=$(base64 -w0 "$(dirname "$0")/extract_large_pdf.py")
exec >>"$LOG" 2>&1

IDS="${LARGE_DOC_IDS:-dom_20191223_especial_2 dom_20201215_especial_37}"
echo "large extract start $(date -Is) pages=$PAGES ids=$IDS"

for round in $(seq 1 "$MAX_ROUNDS"); do
  for doc in $IDS; do
  echo "=== round $round doc=$doc $(date -Is) ==="
  flyctl machine start "$MID" -a "$APP" 2>/dev/null || true
  sleep 22
  if OUT=$(flyctl ssh console -a "$APP" -C "bash -lc 'echo $B64_EXTRACT | base64 -d > /tmp/extract_large_pdf.py && python3 /tmp/extract_large_pdf.py --document-id $doc --pages-per-run $PAGES'" 2>&1); then
    echo "$OUT"
    if echo "$OUT" | grep -q '"status": "complete"'; then
      echo "doc $doc complete"
    fi
    if echo "$OUT" | grep -q '"status": "already_done"'; then
      echo "doc $doc already_done"
    fi
  else
    echo "ssh_fail $doc: $(echo "$OUT" | tail -2)"
  fi
  sleep 55
  done
  if flyctl ssh console -a "$APP" -C 'bash -lc "test -f /data/extracted/dom_20191223_especial_2.json && test -f /data/extracted/dom_20201215_especial_37.json && echo BOTH_OK"' 2>/dev/null | grep -q BOTH_OK; then
    echo "both extracted — rebuilding index"
    B64_REINDEX=$(base64 -w0 "$(dirname "$0")/reindex_fly_incremental.sh")
    flyctl machine start "$MID" -a "$APP" 2>/dev/null || true
    sleep 20
    flyctl ssh console -a "$APP" -C "bash -lc 'echo $B64_REINDEX | base64 -d > /tmp/r.sh && chmod +x /tmp/r.sh && INDEX_ONLY=1 /tmp/r.sh'" 2>&1 | tail -20 || true
  flyctl machine start "$MID" -a "$APP" 2>/dev/null || true
  sleep 18
  flyctl ssh console -a "$APP" -C 'bash -lc "cd /app && OFICIO_DATA_DIR=/data python3 -c \"import sys; sys.path.insert(0, \\\"/app\\\"); from backend.indexing.database import build_index; from backend.ingestion.quality_report import write_quality_report; print(build_index()); print(write_quality_report())\""' 2>&1 | tail -8 || true
    echo "LARGE_EXTRACT_DONE $(date -Is)"
    exit 0
  fi
done
echo "max rounds $(date -Is)"