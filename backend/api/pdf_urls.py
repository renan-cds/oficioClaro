"""URLs de visualização e download de PDF — cópia local ou proxy same-origin seguro."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import quote

from backend.api.safe_paths import safe_data_file, sanitize_document_id
from backend.api.url_allowlist import is_allowed_pdf_url
from backend.indexing.database import connect, db_path
from backend.ingestion.downloader import load_manifest
from backend.paths import RAW_DIR


def local_pdf_path(document_id: str) -> Path | None:
    path = safe_data_file(RAW_DIR, document_id, ".pdf")
    return path if path is not None and path.is_file() else None


def official_source_url(document_id: str) -> str | None:
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        return None
    try:
        manifest = load_manifest()
        entry = (manifest.get("documents") or {}).get(doc_id)
        if entry and entry.get("source_url"):
            return str(entry["source_url"]).strip()
    except (OSError, ValueError):
        pass

    try:
        path = db_path()
        if path.is_file():
            conn = connect(path)
            try:
                row = conn.execute(
                    "SELECT source_url FROM documents WHERE document_id = ?",
                    (doc_id,),
                ).fetchone()
                if row and row["source_url"]:
                    return str(row["source_url"]).strip()
            finally:
                conn.close()
    except (OSError, sqlite3.Error):
        pass

    return None


def viewer_url(
    *,
    document_id: str | None,
    source_url: str | None,
    page_number: int | None = None,
    api_base: str = "",
) -> str | None:
    """Link para abrir PDF na mesma origem (local, proxy por doc_id ou proxy por URL)."""
    prefix = api_base.rstrip("/")
    base: str | None = None
    doc_id = sanitize_document_id(document_id or "") if document_id else None
    if doc_id and (local_pdf_path(doc_id) or official_source_url(doc_id)):
        base = f"{prefix}/api/pdf/{doc_id}"
    elif source_url:
        clean = source_url.split("#")[0].strip()
        if is_allowed_pdf_url(clean, resolve_dns=False):
            base = f"{prefix}/api/pdf/download?url={quote(clean, safe='')}&inline=1"
        else:
            base = clean
    if not base:
        return None
    if page_number:
        return f"{base}#page={page_number}"
    return base


def download_url(
    *,
    document_id: str | None,
    source_url: str | None,
    api_base: str = "",
) -> str | None:
    """Link obrigatório same-origin para baixar o PDF oficial (com attachment)."""
    prefix = api_base.rstrip("/")
    doc_id = sanitize_document_id(document_id or "") if document_id else None
    if doc_id and (local_pdf_path(doc_id) or official_source_url(doc_id)):
        return f"{prefix}/api/pdf/{doc_id}?download=1"
    if source_url:
        clean = source_url.split("#")[0].strip()
        if is_allowed_pdf_url(clean, resolve_dns=False):
            return f"{prefix}/api/pdf/download?url={quote(clean, safe='')}"
        return clean
    return None