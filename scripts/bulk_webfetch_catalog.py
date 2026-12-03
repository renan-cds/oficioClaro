#!/usr/bin/env python3
"""Lista pendências e ingere após o agente gravar fetched_text/*.txt."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.catalog import INVENTORY_PATH, load_inventory
from backend.ingestion.web_text_ingest import ingest_all_fetched
from backend.indexing.database import build_index
from backend.paths import RAW_DIR
from backend.processing.chunker import process_extracted

FETCHED = ROOT / "data/catalog/fetched_text"


def pending() -> list[dict]:
    inv = load_inventory()
    raw = {p.stem for p in RAW_DIR.glob("dom_*.pdf")}
    done = {p.stem for p in FETCHED.glob("*.txt")}
    return [
        d
        for d in inv.get("documents", [])
        if d["document_id"] not in raw and d["document_id"] not in done
    ]


def reindex() -> dict:
    chunk = process_extracted()
    index = build_index()
    ingested = ingest_all_fetched()
    return {"ingested": ingested, "chunk": chunk, "index": index}


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="URLs pendentes (JSON)")
    parser.add_argument("--reindex", action="store_true", help="Ingerir txt e reconstruir índice")
    args = parser.parse_args()
    if args.list:
        print(json.dumps({"pending": pending(), "count": len(pending())}, ensure_ascii=False, indent=2))
        return
    if args.reindex:
        print(json.dumps(reindex(), ensure_ascii=False, indent=2))
        return
    parser.print_help()


if __name__ == "__main__":
    main()