#!/usr/bin/env python3
"""Reindexa todos os JSON em extracted/ um a um (recupera índice após wipe)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.indexing.incremental import index_extracted_document
from backend.paths import EXTRACTED_DIR


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="0 = todos")
    parser.add_argument("--years", default="")
    args = parser.parse_args()
    years = [y.strip() for y in args.years.split(",") if y.strip()]
    paths = sorted(EXTRACTED_DIR.glob("dom_*.json"))
    if years:
        paths = [p for p in paths if any(y in p.name for y in years)]
    if args.limit:
        paths = paths[: args.limit]
    ok = 0
    errors = []
    for path in paths:
        doc_id = path.stem
        try:
            index_extracted_document(doc_id)
            ok += 1
            if ok % 10 == 0:
                print(json.dumps({"progress": ok, "last": doc_id}), flush=True)
        except Exception as exc:  # noqa: BLE001
            errors.append({"document_id": doc_id, "error": str(exc)})
    print(
        json.dumps(
            {"status": "ok", "indexed": ok, "errors": errors[:20], "error_count": len(errors)},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
