"""Relatório de qualidade e aceite da etapa 1."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.ingestion.downloader import load_manifest
from backend.ingestion.catalog import load_all_sources
from backend.paths import EXTRACTED_DIR, PROCESSED_DIR, RAW_DIR, TESTS_DIR


def _golden_cases() -> list[dict[str, Any]]:
    path = TESTS_DIR / "golden_cases.json"
    return json.loads(path.read_text(encoding="utf-8"))


def build_quality_report(*, extracted_dir: Path | None = None) -> dict[str, Any]:
    extracted = extracted_dir or EXTRACTED_DIR
    manifest = load_manifest(RAW_DIR)
    fixture_mode = bool(manifest.get("fixture_mode"))
    golden_manifest = {
        doc_id: record
        for doc_id, record in manifest.get("documents", {}).items()
        if isinstance(record, dict)
        and record.get("status") in {"downloaded", "imported", "skipped"}
    }

    indexed_ids: list[str] = []
    for source in load_all_sources():
        doc_path = extracted / f"{source.document_id}.json"
        if doc_path.exists():
            indexed_ids.append(source.document_id)

    golden_checks: list[dict[str, Any]] = []
    all_ok = True

    for case in _golden_cases():
        expected = case["expected"]
        doc_id = expected["document_id"]
        page_number = expected["page_number"]
        doc_path = extracted / f"{doc_id}.json"
        check: dict[str, Any] = {
            "case_id": case["id"],
            "document_id": doc_id,
            "page_number": page_number,
            "terms": case.get("must_match_terms", []),
            "ok": False,
            "reason": None,
        }
        if not doc_path.exists():
            check["reason"] = "documento não extraído"
            all_ok = False
            golden_checks.append(check)
            continue

        document = json.loads(doc_path.read_text(encoding="utf-8"))
        page = next(
            (p for p in document["pages"] if p["page_number"] == page_number),
            None,
        )
        if page is None:
            check["reason"] = f"página {page_number} ausente"
            all_ok = False
            golden_checks.append(check)
            continue

        text = (page.get("text") or "").lower()
        if not text.strip():
            check["reason"] = "página sem texto"
            all_ok = False
            golden_checks.append(check)
            continue

        missing = [term for term in check["terms"] if term.lower() not in text]
        if missing:
            check["reason"] = f"termos ausentes: {', '.join(missing)}"
            all_ok = False
        else:
            check["ok"] = True
        golden_checks.append(check)

    golden_download_failures = [
        item
        for item in manifest.get("documents", {}).values()
        if isinstance(item, dict) and item.get("status") == "failed"
    ]

    from backend.ingestion.metadata import load_sources

    for source in load_sources():
        if source.is_golden and source.document_id not in golden_manifest:
            all_ok = False

    acceptance = all_ok and not fixture_mode and len(golden_checks) == 3 and all(
        c["ok"] for c in golden_checks
    )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fixture_mode": fixture_mode,
        "acceptance": acceptance,
        "indexed_document_ids": indexed_ids,
        "golden_checks": golden_checks,
        "golden_download_missing": golden_download_failures,
        "notes": (
            "Aceite bloqueado enquanto faltar caso-ouro ou termo esperado na página."
            if not acceptance
            else "Aceite lexical da etapa 1 atendido nos PDFs oficiais."
        ),
    }


def write_quality_report(path: Path | None = None) -> dict[str, Any]:
    target = path or (PROCESSED_DIR / "quality_report.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    report = build_quality_report()
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["output"] = str(target)
    return report