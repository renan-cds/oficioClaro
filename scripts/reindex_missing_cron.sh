#!/usr/bin/env bash
# I1 — fecha lacunas FTS a partir de extracted (rode na Fly / volume /data).
set -euo pipefail
cd /app
export OFICIO_DATA_DIR="${OFICIO_DATA_DIR:-/data}"
LOG="${OFICIO_DATA_DIR}/reindex_missing.log"
{
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) reindex --only-missing ==="
  python3 scripts/reindex_extracted_incremental.py --only-missing --limit "${1:-80}"
  python3 scripts/build_name_mentions.py --limit "${2:-0}" || true
} >>"$LOG" 2>&1
