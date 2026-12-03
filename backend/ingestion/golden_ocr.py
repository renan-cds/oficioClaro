"""OCR condicional apenas em páginas de casos-ouro."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import fitz

from backend.ingestion.metadata import load_sources
from backend.ingestion.ocr import OCRUnavailableError, ocr_page_image
from backend.paths import EXTRACTED_DIR, RAW_DIR, TESTS_DIR


def _golden_page_targets() -> dict[str, int]:
    cases = json.loads((TESTS_DIR / "golden_cases.json").read_text(encoding="utf-8"))
    return {case["expected"]["document_id"]: case["expected"]["page_number"] for case in cases}


def _page_needs_ocr(page: dict[str, Any]) -> bool:
    text = (page.get("text") or "").strip()
    flags = page.get("quality_flags") or []
    return (not text) or page.get("ocr_required") or ("empty" in flags) or ("low_chars" in flags)


def apply_golden_ocr(
    *,
    raw_dir: Path | None = None,
    extracted_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """
    Aplica OCR só na página de cada caso-ouro que não tiver texto útil.

    Falha a etapa se OCR for necessário e indisponível.
    """
    targets = _golden_page_targets()
    raw = raw_dir or RAW_DIR
    extracted = extracted_dir or EXTRACTED_DIR
    outcomes: list[dict[str, Any]] = []

    for source in load_sources():
        if not source.is_golden:
            continue
        page_number = targets.get(source.document_id)
        if page_number is None:
            continue
        json_path = extracted / f"{source.document_id}.json"
        pdf_path = raw / source.filename
        if not json_path.exists() or not pdf_path.exists():
            outcomes.append(
                {
                    "document_id": source.document_id,
                    "status": "skipped",
                    "reason": "arquivo ausente",
                }
            )
            continue

        document = json.loads(json_path.read_text(encoding="utf-8"))
        page = next(
            (p for p in document["pages"] if p["page_number"] == page_number),
            None,
        )
        if page is None or not _page_needs_ocr(page):
            outcomes.append(
                {
                    "document_id": source.document_id,
                    "page_number": page_number,
                    "status": "not_needed",
                }
            )
            continue

        try:
            with fitz.open(pdf_path) as doc:
                pdf_page = doc.load_page(page_number - 1)
                image = pdf_page.get_pixmap().tobytes("png")
            ocr_result = ocr_page_image(image)
        except OCRUnavailableError as exc:
            outcomes.append(
                {
                    "document_id": source.document_id,
                    "page_number": page_number,
                    "status": "failed",
                    "error": str(exc),
                }
            )
            raise

        page.update(
            {
                "text": ocr_result["text"],
                "char_count": len(ocr_result["text"]),
                "extraction_method": "ocr",
                "ocr_required": True,
                "ocr_review_needed": True,
            }
        )
        json_path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        outcomes.append(
            {
                "document_id": source.document_id,
                "page_number": page_number,
                "status": "ocr_applied",
            }
        )
    return outcomes