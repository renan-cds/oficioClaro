#!/usr/bin/env python3
"""Exporta índice lexical pequeno para futura publicação estática."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.indexing.database import connect, db_path
from backend.paths import PROCESSED_DIR


def export_index(output: Path | None = None) -> dict:
    target = output or (ROOT / "frontend" / "data" / "search_index.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path())
    try:
        rows = conn.execute(
            """
            SELECT chunk_id, document_id, edition, edition_label, page_number,
                   act_type, act_number, source_url, substr(text, 1, 600) AS excerpt
            FROM chunks
            ORDER BY document_id, page_number, chunk_id
            """
        ).fetchall()
        payload = {
            "municipality": "Bauru",
            "publication_type": "DO",
            "chunks": [dict(row) for row in rows],
        }
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        meta_path = PROCESSED_DIR / "static_export.json"
        meta = {"output": str(target), "chunks": len(payload["chunks"])}
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        return meta
    finally:
        conn.close()


if __name__ == "__main__":
    print(json.dumps(export_index(), ensure_ascii=False, indent=2))