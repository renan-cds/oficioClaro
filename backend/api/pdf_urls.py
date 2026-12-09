"""URLs de visualização de PDF — cópia local quando existir, senão portal oficial."""

from __future__ import annotations

from pathlib import Path

from backend.api.safe_paths import safe_data_file, sanitize_document_id
from backend.ingestion.downloader import load_manifest
from backend.paths import RAW_DIR


def local_pdf_path(document_id: str) -> Path | None:
    path = safe_data_file(RAW_DIR, document_id, ".pdf")
    return path if path is not None and path.is_file() else None


def official_source_url(document_id: str) -> str | None:
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        return None
    manifest = load_manifest()
    entry = (manifest.get("documents") or {}).get(doc_id)
    if entry and entry.get("source_url"):
        return str(entry["source_url"])
    return None


def viewer_url(
    *,
    document_id: str | None,
    source_url: str | None,
    page_number: int | None = None,
    api_base: str = "",
) -> str | None:
    """Link para abrir/baixar: preferência PDF espelhado na API."""
    base: str | None = None
    if document_id and local_pdf_path(document_id):
        prefix = api_base.rstrip("/")
        base = f"{prefix}/api/pdf/{document_id}"
    elif source_url:
        base = source_url.split("#")[0]
    if not base:
        return None
    if page_number:
        return f"{base}#page={page_number}"
    return base


def download_url(*, document_id: str | None, source_url: str | None, api_base: str = "") -> str | None:
    if document_id and local_pdf_path(document_id):
        prefix = api_base.rstrip("/")
        return f"{prefix}/api/pdf/{document_id}?download=1"
    if source_url:
        return source_url.split("#")[0]
    return None