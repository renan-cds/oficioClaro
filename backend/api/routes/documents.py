"""Entrega de PDFs oficiais espelhados em data/raw (download que funciona na mesma origem)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from backend.api.pdf_urls import local_pdf_path, official_source_url
from backend.api.safe_paths import sanitize_document_id

router = APIRouter(prefix="/api", tags=["documents"])


@router.get("/pdf/{document_id}")
def get_pdf(document_id: str, download: bool = False):
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id inválido.")
    path = local_pdf_path(doc_id)
    if path:
        filename = path.name
        if filename.startswith("dom_"):
            filename = filename.replace("dom_", "do_", 1)
        if not filename.lower().endswith(".pdf"):
            filename = f"{filename}.pdf"
        return FileResponse(
            path,
            media_type="application/pdf",
            filename=filename if download else None,
            headers={
                "Cache-Control": "public, max-age=86400",
            },
        )

    official = official_source_url(doc_id)
    if official:
        if download:
            return RedirectResponse(official, status_code=302)
        raise HTTPException(
            status_code=404,
            detail={
                "message": "PDF não disponível neste servidor.",
                "official_url": official,
            },
        )

    raise HTTPException(status_code=404, detail="Documento não encontrado.")


@router.get("/pdf/{document_id}/status")
def pdf_status(document_id: str) -> dict:
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id inválido.")
    path = local_pdf_path(doc_id)
    return {
        "document_id": doc_id,
        "mirrored": path is not None,
        "bytes": path.stat().st_size if path else None,
        "official_url": official_source_url(doc_id),
        "viewer_url": f"/api/pdf/{doc_id}" if path else official_source_url(doc_id),
    }