"""Texto das páginas N-1, N e N+1 em torno de um hit."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from backend.api.safe_paths import safe_data_file, sanitize_document_id
from backend.indexing.database import connect, db_path
from backend.paths import EXTRACTED_DIR, RAW_DIR

logger = logging.getLogger(__name__)


def _from_extracted(document_id: str) -> dict[int, str]:
    path = safe_data_file(EXTRACTED_DIR, document_id, ".json")
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: dict[int, str] = {}
    for page in data.get("pages") or []:
        try:
            num = int(page.get("page_number"))
        except (TypeError, ValueError):
            continue
        text = (page.get("text") or "").strip()
        if text:
            out[num] = text
    return out


def _from_chunks(document_id: str, pages: list[int]) -> dict[int, str]:
    doc_id = sanitize_document_id(document_id)
    if not pages or not doc_id:
        return {}
    out: dict[int, str] = {}
    try:
        db = connect(db_path())
    except (OSError, sqlite3.Error):
        return {}
    try:
        placeholders = ",".join("?" for _ in pages)
        rows = db.execute(
            f"""
            SELECT page_number, text FROM chunks
            WHERE document_id = ? AND page_number IN ({placeholders})
            ORDER BY page_number, chunk_id
            """,
            [doc_id, *pages],
        ).fetchall()
        grouped: dict[int, list[str]] = {}
        for row in rows:
            txt = (row["text"] or "").strip()
            if not txt:
                continue
            pnum = int(row["page_number"])
            grouped.setdefault(pnum, []).append(txt)
        for pnum, parts in grouped.items():
            # Junta janelas da mesma página sem duplicar demais.
            out[pnum] = "\n".join(parts)
    except sqlite3.Error:
        return {}
    finally:
        db.close()
    return out


def _from_pdf(document_id: str, pages: list[int]) -> dict[int, str]:
    pdf = safe_data_file(RAW_DIR, document_id, ".pdf")
    if pdf is None or not pdf.is_file() or not pages:
        return {}
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {}
    out: dict[int, str] = {}
    try:
        doc = fitz.open(pdf)
    except Exception:  # noqa: BLE001
        return {}
    try:
        for page in pages:
            idx = page - 1
            if idx < 0 or idx >= doc.page_count:
                continue
            text = (doc.load_page(idx).get_text("text") or "").strip()
            if text:
                out[page] = text
    finally:
        doc.close()
    return out


def adjacent_page_numbers(page: int, *, radius: int = 1) -> list[int]:
    center = max(1, int(page))
    r = max(0, int(radius))
    return [p for p in range(center - r, center + r + 1) if p >= 1]


def load_adjacent_pages(
    document_id: str,
    page: int,
    *,
    radius: int = 1,
) -> dict[str, Any]:
    """
    Carrega texto das páginas em torno do hit.
    Preferência: extracted JSON → chunks SQLite → PDF bruto.
    """
    doc_id = sanitize_document_id(document_id) or ""
    wanted = adjacent_page_numbers(page, radius=radius)
    if not doc_id or not wanted:
        return {
            "document_id": doc_id,
            "hit_page": page,
            "pages_used": [],
            "pages": {},
            "source": "none",
        }

    extracted = _from_extracted(doc_id)
    pages: dict[int, str] = {
        p: extracted[p] for p in wanted if p in extracted and extracted[p].strip()
    }
    source = "extracted" if pages else "none"

    missing = [p for p in wanted if p not in pages]
    if missing:
        from_chunks = _from_chunks(doc_id, missing)
        for p, text in from_chunks.items():
            if text.strip():
                pages[p] = text
                source = "chunks" if source == "none" else source
        missing = [p for p in wanted if p not in pages]

    if missing:
        from_pdf = _from_pdf(doc_id, missing)
        for p, text in from_pdf.items():
            if text.strip():
                pages[p] = text
                source = "pdf" if source == "none" else (
                    "mixed" if source != "pdf" else "pdf"
                )

    used = [p for p in wanted if p in pages]
    return {
        "document_id": doc_id,
        "hit_page": max(1, int(page)),
        "pages_used": used,
        "pages": {str(p): pages[p] for p in used},
        "source": source if used else "none",
    }
