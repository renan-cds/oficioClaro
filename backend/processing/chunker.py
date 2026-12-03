"""Chunking por página: página cita, trecho recupera."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.paths import EXTRACTED_DIR, PROCESSED_DIR
from backend.processing.act_detector import enrich_chunk_metadata
from backend.processing.normalizer import normalize_text

# Parâmetros experimentais da etapa 1 (~4 chars/token em PT-BR aproximado).
TARGET_CHARS = 500 * 4  # ~500 tokens
OVERLAP_CHARS = 60 * 4  # ~60 tokens
MIN_CHUNK_CHARS = 80

PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


def _split_paragraphs(text: str) -> list[str]:
    parts = [part.strip() for part in PARAGRAPH_SPLIT.split(text) if part.strip()]
    if parts:
        return parts
    stripped = text.strip()
    return [stripped] if stripped else []


def chunk_page(
    *,
    document: dict[str, Any],
    page: dict[str, Any],
    target_chars: int = TARGET_CHARS,
    overlap_chars: int = OVERLAP_CHARS,
) -> list[dict[str, Any]]:
    """Gera chunks de uma página sem atravessar limites de página."""
    text = normalize_text(page.get("text") or "")
    if len(text) < MIN_CHUNK_CHARS:
        return []

    paragraphs = _split_paragraphs(text)
    windows: list[str] = []
    current = ""

    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= target_chars:
            current = candidate
            continue
        if current:
            windows.append(current)
        if len(paragraph) <= target_chars:
            # Sobreposição simples com o final do chunk anterior.
            if windows and overlap_chars > 0:
                tail = windows[-1][-overlap_chars:]
                current = f"{tail}\n\n{paragraph}".strip()
            else:
                current = paragraph
        else:
            start = 0
            while start < len(paragraph):
                end = min(start + target_chars, len(paragraph))
                windows.append(paragraph[start:end].strip())
                if end >= len(paragraph):
                    break
                start = max(end - overlap_chars, start + 1)
            current = ""

    if current:
        windows.append(current)

    chunks: list[dict[str, Any]] = []
    edition = document.get("edition")
    edition_label = document.get("edition_label")
    page_number = page["page_number"]
    id_key = (
        str(edition)
        if edition is not None
        else document["document_id"].removeprefix("dom_")
    )
    for index, window in enumerate(windows, start=1):
        if len(window) < MIN_CHUNK_CHARS:
            continue
        chunk = {
            "chunk_id": f"dom_{id_key}_p{page_number}_c{index:02d}",
            "document_id": document["document_id"],
            "municipality": document["municipality"],
            "publication_type": document.get("publication_type", "DO"),
            "edition": edition,
            "edition_label": edition_label,
            "publication_date": document["publication_date"],
            "page_number": page_number,
            "text": window,
            "source_url": document["source_url"],
            "extraction_method": page.get("extraction_method", "pymupdf"),
            "act_type": None,
            "act_number": None,
            "department": None,
            "metadata_confidence": None,
        }
        chunks.append(enrich_chunk_metadata(chunk))
    return chunks


def chunk_document(document: dict[str, Any]) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for page in document["pages"]:
        chunks.extend(chunk_page(document=document, page=page))
    return chunks


def process_extracted(
    *,
    extracted_dir: Path | None = None,
    processed_dir: Path | None = None,
) -> dict[str, Any]:
    """Lê JSONs extraídos, gera chunks e grava artefato processado."""
    source_dir = extracted_dir or EXTRACTED_DIR
    target_dir = processed_dir or PROCESSED_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    all_chunks: list[dict[str, Any]] = []
    documents_summary: list[dict[str, Any]] = []

    for path in sorted(source_dir.glob("dom_*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        chunks = chunk_document(document)
        all_chunks.extend(chunks)
        documents_summary.append(
            {
                "document_id": document["document_id"],
                "edition": document["edition"],
                "page_count": document["page_count"],
                "chunk_count": len(chunks),
            }
        )

    output = {
        "municipality": "Bauru",
        "stage": 1,
        "documents": documents_summary,
        "chunks": all_chunks,
    }
    out_path = target_dir / "chunks.json"
    out_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "status": "ok",
        "documents": len(documents_summary),
        "chunks": len(all_chunks),
        "output": str(out_path),
    }


def main() -> None:
    print(json.dumps(process_extracted(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
