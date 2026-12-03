"""URLs de visualização de PDF — cópia local quando existir, senão portal oficial."""

from __future__ import annotations

from pathlib import Path

from backend.ingestion.downloader import load_manifest
from backend.paths import RAW_DIR


def local_pdf_path(document_id: str) -> Path | None:
    path = RAW_DIR / f"{document_id}.pdf"
    return path if path.is_file() else None


def official_source_url(document_id: str) -> str | None:
    manifest = load_manifest()
    entry = (manifest.get("documents") or {}).get(document_id)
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