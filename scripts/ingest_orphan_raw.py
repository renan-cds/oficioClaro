#!/usr/bin/env python3
"""Extrai e indexa PDFs órfãos em data/raw (incremental, sem OOM)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.indexing.incremental import ingest_orphans, list_orphan_raw_pdfs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument(
        "--years",
        default="",
        help="Filtro CSV de anos no nome do arquivo (ex.: 2025,2026)",
    )
    parser.add_argument("--list-only", action="store_true")
    args = parser.parse_args()
    years = [y.strip() for y in args.years.split(",") if y.strip()]
    if args.list_only:
        orphans = list_orphan_raw_pdfs()
        if years:
            orphans = [p for p in orphans if any(y in p.name for y in years)]
        print(json.dumps({"count": len(orphans), "files": [p.name for p in orphans[:50]]}, ensure_ascii=False, indent=2))
        return
    result = ingest_orphans(limit=args.limit, years=years or None)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
