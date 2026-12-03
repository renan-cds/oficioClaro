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
from backend.indexing.scope import build_scope_note
from backend.paths import PROCESSED_DIR


def export_index(output: Path | None = None, *, demo: bool = False) -> dict:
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
        quality_path = PROCESSED_DIR / "quality_report.json"
        quality = {}
        if quality_path.exists():
            quality = json.loads(quality_path.read_text(encoding="utf-8"))

        meta = {
            "output": str(target),
            "chunks": len(payload["chunks"]),
            "demo": demo,
            "acceptance": bool(quality.get("acceptance")),
            "fixture_mode": bool(quality.get("fixture_mode")),
            "scope_note": build_scope_note(),
            "generated_at": quality.get("generated_at"),
        }
        meta_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        export_meta = target.parent / "export_meta.json"
        export_meta.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return meta
    finally:
        conn.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Exporta mesmo sem acceptance (demonstração GitHub Pages).",
    )
    args = parser.parse_args()
    print(json.dumps(export_index(demo=args.demo), ensure_ascii=False, indent=2))