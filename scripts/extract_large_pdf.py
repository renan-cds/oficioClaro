#!/usr/bin/env python3
"""Extração incremental de PDFs grandes (janelas curtas na Fly trial)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fitz

from backend.ingestion.downloader import load_manifest, sha256_file
from backend.ingestion.metadata import SourceDocument, load_sources
from backend.ingestion.pdf_extractor import _quality_flags
from backend.paths import RAW_DIR

SKIP_PATH_NAME = "skipped_large_pdfs.json"
LEGACY_PROGRESS_SUFFIX = ".extract_progress.json"
META_SUFFIX = ".extract_meta.json"
PAGES_SUFFIX = ".pages.jsonl"


def _find_source(document_id: str, sources_path: Path | None) -> SourceDocument:
    for src in load_sources(sources_path):
        if src.document_id == document_id:
            return src
    raise SystemExit(f"document_id não encontrado em sources: {document_id}")


def _page_dict(doc: fitz.Document, index: int) -> dict:
    page = doc.load_page(index)
    text = page.get_text("text") or ""
    flags = _quality_flags(text)
    ocr_required = "empty" in flags or "low_chars" in flags
    return {
        "page_number": index + 1,
        "text": text,
        "char_count": len(text),
        "extraction_method": "pymupdf" if text.strip() else "none",
        "ocr_required": ocr_required,
        "ocr_review_needed": ocr_required,
        "quality_flags": flags,
    }


def _remove_from_skip_list(data_dir: Path, document_id: str) -> None:
    skip_path = data_dir / SKIP_PATH_NAME
    if not skip_path.exists():
        return
    payload = json.loads(skip_path.read_text(encoding="utf-8"))
    ids = {x for x in payload.get("document_ids", []) if x != document_id}
    skip_path.write_text(
        json.dumps({"document_ids": sorted(ids)}, indent=2) + "\n",
        encoding="utf-8",
    )


def _migrate_legacy(extracted_dir: Path, document_id: str) -> Path | None:
    legacy = extracted_dir / f"{document_id}{LEGACY_PROGRESS_SUFFIX}"
    if not legacy.exists():
        return None
    progress = json.loads(legacy.read_text(encoding="utf-8"))
    meta_path = extracted_dir / f"{document_id}{META_SUFFIX}"
    pages_path = extracted_dir / f"{document_id}{PAGES_SUFFIX}"
    meta = {
        "next_page_index": progress.get("next_page_index", 0),
        "sha256": progress.get("sha256"),
        "source": progress.get("source"),
    }
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pages_path.open("w", encoding="utf-8") as out:
        for page in progress.get("pages", []):
            out.write(json.dumps(page, ensure_ascii=False) + "\n")
    legacy.unlink()
    return meta_path


def _finalize(
    *,
    source: SourceDocument,
    pdf_path: Path,
    meta: dict,
    pages_path: Path,
    final_path: Path,
    data_dir: Path,
    document_id: str,
    page_count: int,
) -> None:
    pages: list[dict] = []
    with pages_path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                pages.append(json.loads(line))
    document = {
        "document_id": document_id,
        "municipality": "Bauru",
        "publication_type": source.publication_type,
        "publication_date": source.publication_date,
        "edition": source.edition,
        "edition_label": source.edition_label,
        "role": source.role,
        "source_url": source.source_url,
        "sha256": meta["sha256"],
        "page_count": page_count,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "local_path": str(pdf_path),
        "pages": pages,
        "large_pdf_incremental": True,
    }
    final_path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    pages_path.unlink(missing_ok=True)
    (final_path.parent / f"{document_id}{META_SUFFIX}").unlink(missing_ok=True)
    _remove_from_skip_list(data_dir, document_id)


def run(
    document_id: str,
    *,
    pages_per_run: int = 30,
    sources_path: Path | None = None,
    data_dir: Path | None = None,
) -> dict:
    data_dir = data_dir or RAW_DIR.parent
    extracted_dir = data_dir / "extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = data_dir / "raw"
    sources_path = sources_path or (data_dir / "sources_merged.json")

    source = _find_source(document_id, sources_path)
    pdf_path = raw_dir / source.filename
    if not pdf_path.exists():
        raise SystemExit(f"PDF ausente: {pdf_path}")

    final_path = extracted_dir / f"{document_id}.json"
    if final_path.exists():
        return {"status": "already_done", "document_id": document_id}

    meta_path = extracted_dir / f"{document_id}{META_SUFFIX}"
    pages_path = extracted_dir / f"{document_id}{PAGES_SUFFIX}"
    if not meta_path.exists():
        migrated = _migrate_legacy(extracted_dir, document_id)
        if migrated is None:
            manifest = load_manifest(raw_dir)
            recorded = manifest.get("documents", {}).get(document_id, {})
            meta = {
                "next_page_index": 0,
                "sha256": recorded.get("sha256") or sha256_file(pdf_path),
                "source": {
                    "document_id": source.document_id,
                    "publication_date": source.publication_date,
                    "edition": source.edition,
                    "edition_label": source.edition_label,
                    "role": source.role,
                    "source_url": source.source_url,
                    "publication_type": source.publication_type,
                },
            }
            meta_path.write_text(json.dumps(meta), encoding="utf-8")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    start = int(meta["next_page_index"])

    with fitz.open(pdf_path) as doc:
        total = doc.page_count
        end = min(start + pages_per_run, total)
        with pages_path.open("a", encoding="utf-8") as out:
            for index in range(start, end):
                out.write(json.dumps(_page_dict(doc, index), ensure_ascii=False) + "\n")
        meta["next_page_index"] = end
        meta_path.write_text(json.dumps(meta), encoding="utf-8")

        if end >= total:
            _finalize(
                source=source,
                pdf_path=pdf_path,
                meta=meta,
                pages_path=pages_path,
                final_path=final_path,
                data_dir=data_dir,
                document_id=document_id,
                page_count=total,
            )
            return {
                "status": "complete",
                "document_id": document_id,
                "page_count": total,
            }

    return {
        "status": "in_progress",
        "document_id": document_id,
        "pages_done": end,
        "page_count": total,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrai PDF grande em lotes de páginas.")
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--pages-per-run", type=int, default=30)
    parser.add_argument("--sources", type=Path, default=None)
    args = parser.parse_args()
    print(json.dumps(run(args.document_id, pages_per_run=args.pages_per_run, sources_path=args.sources)))


if __name__ == "__main__":
    main()