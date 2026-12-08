#!/usr/bin/env python3
"""Reindexa JSON em extracted/ (recupera índice após wipe ou fecha lacunas)."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.indexing.database import connect, db_path, init_schema
from backend.indexing.incremental import index_extracted_document
from backend.paths import EXTRACTED_DIR


def _already_indexed(db: sqlite3.Connection) -> set[str]:
    try:
        rows = db.execute("SELECT document_id FROM documents").fetchall()
    except sqlite3.Error:
        return set()
    return {str(r[0] if not hasattr(r, "keys") else r["document_id"]) for r in rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="0 = todos")
    parser.add_argument("--years", default="")
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Pula document_id já presente em documents",
    )
    args = parser.parse_args()
    years = [y.strip() for y in args.years.split(",") if y.strip()]
    paths = sorted(EXTRACTED_DIR.glob("dom_*.json"))
    if years:
        paths = [p for p in paths if any(y in p.name for y in years)]

    db = connect(db_path())
    try:
        init_schema(db)
        known = _already_indexed(db) if args.only_missing else set()
    finally:
        db.close()

    if args.only_missing:
        paths = [p for p in paths if p.stem not in known]

    if args.limit:
        paths = paths[: args.limit]

    ok = 0
    skipped = len(known) if args.only_missing else 0
    errors = []
    for path in paths:
        doc_id = path.stem
        try:
            index_extracted_document(doc_id)
            ok += 1
            if ok % 10 == 0:
                print(
                    json.dumps(
                        {"progress": ok, "last": doc_id, "remaining": len(paths) - ok}
                    ),
                    flush=True,
                )
        except Exception as exc:  # noqa: BLE001
            errors.append({"document_id": doc_id, "error": str(exc)})
    print(
        json.dumps(
            {
                "status": "ok",
                "indexed": ok,
                "already_indexed_skipped": skipped,
                "queued": len(paths),
                "errors": errors[:20],
                "error_count": len(errors),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
