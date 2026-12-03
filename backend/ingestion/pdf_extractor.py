"""Extração de texto por página com PyMuPDF (página 1-based)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitz

from backend.ingestion.downloader import load_manifest, sha256_file
from backend.ingestion.metadata import SourceDocument, load_sources
from backend.paths import EXTRACTED_DIR, RAW_DIR

# Páginas com menos caracteres que isso são candidatas a OCR/revisão.
LOW_CHAR_THRESHOLD = 40


def _quality_flags(text: str) -> list[str]:
    flags: list[str] = []
    stripped = text.strip()
    if not stripped:
        flags.append("empty")
        return flags
    if len(stripped) < LOW_CHAR_THRESHOLD:
        flags.append("low_chars")
    if "\ufffd" in text or "�" in text:
        flags.append("replacement_chars")
    return flags


def extract_pdf(
    pdf_path: Path,
    source: SourceDocument,
    *,
    sha256: str | None = None,
) -> dict[str, Any]:
    """Extrai texto página a página preservando numeração do visualizador (1-based)."""
    digest = sha256 or sha256_file(pdf_path)
    pages: list[dict[str, Any]] = []

    with fitz.open(pdf_path) as doc:
        page_count = doc.page_count
        for index in range(page_count):
            page = doc.load_page(index)
            text = page.get_text("text") or ""
            flags = _quality_flags(text)
            ocr_required = "empty" in flags or "low_chars" in flags
            pages.append(
                {
                    "page_number": index + 1,
                    "text": text,
                    "char_count": len(text),
                    "extraction_method": "pymupdf" if text.strip() else "none",
                    "ocr_required": ocr_required,
                    "ocr_review_needed": ocr_required,
                    "quality_flags": flags,
                }
            )

    return {
        "document_id": source.document_id,
        "municipality": "Bauru",
        "publication_type": source.publication_type,
        "publication_date": source.publication_date,
        "edition": source.edition,
        "edition_label": source.edition_label,
        "role": source.role,
        "source_url": source.source_url,
        "sha256": digest,
        "page_count": len(pages),
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "local_path": str(pdf_path),
        "pages": pages,
    }


def extract_all(
    *,
    raw_dir: Path | None = None,
    extracted_dir: Path | None = None,
    sources_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Extrai todos os PDFs baixados da etapa 1 e grava JSON por documento."""
    target_raw = raw_dir or RAW_DIR
    target_extracted = extracted_dir or EXTRACTED_DIR
    target_extracted.mkdir(parents=True, exist_ok=True)

    manifest = load_manifest(target_raw)
    results: list[dict[str, Any]] = []

    for source in load_sources(sources_path):
        pdf_path = target_raw / source.filename
        if not pdf_path.exists():
            results.append(
                {
                    "document_id": source.document_id,
                    "status": "failed",
                    "error": f"PDF ausente: {pdf_path}",
                }
            )
            continue

        recorded = manifest.get("documents", {}).get(source.document_id, {})
        document = extract_pdf(
            pdf_path,
            source,
            sha256=recorded.get("sha256"),
        )
        out_path = target_extracted / f"{source.document_id}.json"
        out_path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        results.append(
            {
                "document_id": source.document_id,
                "status": "extracted",
                "page_count": document["page_count"],
                "pages_needing_ocr": sum(
                    1 for page in document["pages"] if page["ocr_required"]
                ),
                "output": str(out_path),
            }
        )
    return results


def get_page_text(document: dict[str, Any], page_number: int) -> str:
    for page in document["pages"]:
        if page["page_number"] == page_number:
            return page["text"]
    raise KeyError(f"Página {page_number} não encontrada em {document['document_id']}")


def main() -> None:
    results = extract_all()
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
