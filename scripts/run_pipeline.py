#!/usr/bin/env python3
"""Pipeline reproduzível da etapa 1: download → extração → chunking → índice."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.downloader import download_all
from backend.ingestion.pdf_extractor import extract_all
from backend.indexing.database import build_index
from backend.processing.chunker import process_extracted


def run(force_download: bool = False, use_fixtures: bool = False) -> dict:
    steps = {}
    if use_fixtures:
        from scripts.make_dev_fixtures import main as make_fixtures

        make_fixtures()
        steps["download"] = [{"status": "fixture", "warning": "PDFs sintéticos de desenvolvimento"}]
    else:
        steps["download"] = download_all(force=force_download)
        failed = [item for item in steps["download"] if item.get("status") == "failed"]
        if failed:
            return {"status": "failed", "stage": "download", "details": steps}

    steps["extract"] = extract_all()
    failed = [item for item in steps["extract"] if item.get("status") == "failed"]
    if failed:
        return {"status": "failed", "stage": "extract", "details": steps}

    steps["chunk"] = process_extracted()
    steps["index"] = build_index()
    return {"status": "ok", "details": steps}


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa o pipeline da etapa 1.")
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument(
        "--use-fixtures",
        action="store_true",
        help="Usa PDFs sintéticos locais quando o portal oficial estiver inacessível.",
    )
    args = parser.parse_args()
    result = run(force_download=args.force_download, use_fixtures=args.use_fixtures)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] != "ok":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
