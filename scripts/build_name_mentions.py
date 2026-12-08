#!/usr/bin/env python3
"""Backfill da tabela name_mentions a partir de data/extracted (I3)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.indexing.database import connect, db_path, init_schema
from backend.indexing.name_index import replace_name_mentions_for_document
from backend.paths import EXTRACTED_DIR


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    paths = sorted(EXTRACTED_DIR.glob("dom_*.json"))
    if args.limit:
        paths = paths[: args.limit]
    db = connect(db_path())
    total = 0
    try:
        init_schema(db)
        for index, path in enumerate(paths, start=1):
            data = json.loads(path.read_text(encoding="utf-8"))
            doc_id = data.get("document_id") or path.stem
            n = replace_name_mentions_for_document(
                db, doc_id, list(data.get("pages") or [])
            )
            total += n
            if index % 25 == 0:
                db.commit()
                print(json.dumps({"progress": index, "rows": total}), flush=True)
        db.commit()
    finally:
        db.close()
    print(json.dumps({"status": "ok", "documents": len(paths), "rows": total}))


if __name__ == "__main__":
    main()
