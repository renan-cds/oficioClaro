#!/usr/bin/env python3
"""Pipeline reproduzível: download → extração → OCR → chunk → índice → relatório."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.discovery import write_discovery_report
from backend.ingestion.downloader import download_all, save_manifest, load_manifest
from backend.ingestion.golden_ocr import apply_golden_ocr
from backend.ingestion.pdf_extractor import extract_all
from backend.ingestion.quality_report import write_quality_report
from backend.indexing.database import build_index
from backend.paths import RAW_DIR
from backend.processing.chunker import process_extracted


def run(
    force_download: bool = False,
    use_fixtures: bool = False,
    skip_discovery: bool = False,
    demo_static_export: bool = False,
    skip_download: bool = False,
    sources_path: Path | None = None,
) -> dict:
    steps: dict = {}
    golden_failed = False
    any_failed = False

    if skip_download:
        manifest = load_manifest(RAW_DIR)
        manifest.pop("fixture_mode", None)
        save_manifest(manifest, RAW_DIR)
        steps["download"] = {"status": "skipped", "fixture_mode": False}
    elif use_fixtures:
        from scripts.make_dev_fixtures import main as make_fixtures

        make_fixtures()
        steps["download"] = {"results": [{"status": "fixture"}], "fixture_mode": True}
        manifest = load_manifest(RAW_DIR)
        manifest["fixture_mode"] = True
        save_manifest(manifest, RAW_DIR)
    else:
        dl = download_all(force=force_download, sources_path=sources_path)
        steps["download"] = dl
        golden_failed = dl.get("golden_failed", False)
        any_failed = dl.get("any_failed", False)

    if not skip_discovery:
        steps["discovery"] = str(write_discovery_report())

    steps["extract"] = extract_all(sources_path=sources_path)
    failed_extract = [x for x in steps["extract"] if x.get("status") == "failed"]
    if failed_extract:
        any_failed = True

    try:
        steps["golden_ocr"] = apply_golden_ocr()
        failed_ocr = [x for x in steps["golden_ocr"] if x.get("status") == "failed"]
        if failed_ocr:
            golden_failed = True
            any_failed = True
    except Exception as exc:  # noqa: BLE001
        steps["golden_ocr"] = {"status": "failed", "error": str(exc)}
        golden_failed = True
        any_failed = True

    steps["chunk"] = process_extracted()
    steps["index"] = build_index()
    steps["quality"] = write_quality_report()

    acceptance = bool(steps["quality"].get("acceptance"))
    steps["stage2"] = {"enabled": False, "reason": "aceite da etapa 1 pendente"}
    from backend.indexing.embeddings import build_vector_index, hybrid_search_enabled

    if hybrid_search_enabled() and acceptance:
        try:
            steps["stage2"] = build_vector_index()
            steps["stage2"]["enabled"] = True
        except Exception as exc:  # noqa: BLE001
            steps["stage2"] = {"enabled": False, "error": str(exc)}

    if acceptance or demo_static_export:
        from scripts.export_static_index import export_index

        steps["static_export"] = export_index(demo=demo_static_export and not acceptance)

    if golden_failed or any_failed:
        status = "incomplete"
    elif not acceptance:
        status = "pending_acceptance"
    else:
        status = "ok"

    return {
        "status": status,
        "acceptance": acceptance,
        "golden_failed": golden_failed,
        "any_failed": any_failed,
        "details": steps,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa o pipeline da etapa 1.")
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--use-fixtures", action="store_true")
    parser.add_argument("--skip-discovery", action="store_true")
    parser.add_argument(
        "--demo-static-export",
        action="store_true",
        help="Exporta frontend/data mesmo sem acceptance (Pages).",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Usa PDFs já em data/raw/ (ex.: import_official_pdfs.py).",
    )
    parser.add_argument(
        "--sources",
        type=Path,
        default=None,
        help="Lista alternativa (ex.: data/sources_merged.json após harvest).",
    )
    args = parser.parse_args()
    if args.skip_download and args.use_fixtures:
        raise SystemExit("Use apenas um de: --skip-download ou --use-fixtures")
    result = run(
        force_download=args.force_download,
        use_fixtures=args.use_fixtures,
        skip_discovery=args.skip_discovery,
        demo_static_export=args.demo_static_export,
        skip_download=args.skip_download,
        sources_path=args.sources,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] == "incomplete":
        raise SystemExit(1)
    if not result.get("acceptance") and not args.demo_static_export:
        raise SystemExit(1)


if __name__ == "__main__":
    main()