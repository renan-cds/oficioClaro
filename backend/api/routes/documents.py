"""Entrega de PDFs oficiais (espelho local ou streaming same-origin via proxy PMB)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

from backend.api.pdf_urls import local_pdf_path, official_source_url
from backend.api.rate_limit import enforce_rate_limit
from backend.api.safe_paths import sanitize_document_id
from backend.api.url_allowlist import is_allowed_pdf_url
from backend.ingestion.pmb_proxy import build_pmb_client, pmb_proxy_config

router = APIRouter(prefix="/api", tags=["documents"])

_MAX_STREAM_BYTES = 40 * 1024 * 1024
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _should_resolve_dns() -> bool:
    if os.getenv("OFICIO_ALLOWLIST_SKIP_DNS", "").strip().lower() in (
        "1",
        "true",
        "yes",
    ):
        return False
    proxy_url, _ = pmb_proxy_config()
    return not bool(proxy_url)


def _safe_pdf_filename(url: str, fallback_id: str | None = None) -> str:
    path = unquote(urlparse((url or "").split("#")[0].split("?")[0]).path)
    candidate = Path(path).name or (fallback_id or "documento_oficial")
    cleaned = _SAFE_FILENAME_RE.sub("_", candidate).strip("._")
    if not cleaned:
        cleaned = "documento_oficial"
    if cleaned.startswith("dom_"):
        cleaned = cleaned.replace("dom_", "do_", 1)
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:120]


def _stream_remote_pdf(
    url: str,
    *,
    filename: str,
    attachment: bool,
) -> StreamingResponse:
    clean_url = (url or "").strip().split("#")[0]
    resolve_dns = _should_resolve_dns()
    if not is_allowed_pdf_url(clean_url, resolve_dns=resolve_dns):
        raise HTTPException(
            status_code=403,
            detail="URL fora da allowlist de domínios oficiais.",
        )

    client = build_pmb_client(
        timeout=httpx.Timeout(60.0, connect=15.0),
        follow_redirects=False,
    )
    current = clean_url
    resp: httpx.Response | None = None
    try:
        for _ in range(5):
            if not is_allowed_pdf_url(current, resolve_dns=resolve_dns):
                raise HTTPException(
                    status_code=403,
                    detail="Redirect bloqueado pela política anti-SSRF.",
                )
            req = client.build_request("GET", current)
            resp = client.send(req, stream=True)
            if resp.is_redirect:
                loc = resp.headers.get("location")
                resp.close()
                resp = None
                if not loc:
                    raise HTTPException(
                        status_code=502,
                        detail={
                            "message": "Redirect inválido ao baixar PDF oficial.",
                            "official_url": clean_url,
                        },
                    )
                current = urljoin(current, loc)
                continue
            break
        else:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Muitos redirecionamentos no portal oficial.",
                    "official_url": clean_url,
                },
            )

        if resp is None:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Falha ao obter resposta do portal oficial.",
                    "official_url": clean_url,
                },
            )
        if resp.status_code != 200:
            code = resp.status_code
            resp.close()
            raise HTTPException(
                status_code=404 if code == 404 else 502,
                detail={
                    "message": f"Portal oficial retornou HTTP {code}.",
                    "official_url": clean_url,
                },
            )

        iterator = resp.iter_bytes(chunk_size=65536)
        first_chunk = b""
        for chunk in iterator:
            if chunk:
                first_chunk = chunk
                break

        if not first_chunk.startswith(b"%PDF"):
            resp.close()
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Conteúdo retornado pelo portal não é um PDF válido.",
                    "official_url": clean_url,
                },
            )
    except HTTPException:
        if resp is not None:
            resp.close()
        client.close()
        raise
    except Exception as exc:  # noqa: BLE001
        if resp is not None:
            resp.close()
        client.close()
        raise HTTPException(
            status_code=502,
            detail={
                "message": f"Erro ao consultar PDF oficial: {exc}",
                "official_url": clean_url,
            },
        ) from exc

    def _body_stream():
        total = 0
        try:
            total += len(first_chunk)
            if total <= _MAX_STREAM_BYTES:
                yield first_chunk
                for chunk in iterator:
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > _MAX_STREAM_BYTES:
                        break
                    yield chunk
        finally:
            resp.close()
            client.close()

    disposition = "attachment" if attachment else "inline"
    return StreamingResponse(
        _body_stream(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/pdf/download")
def download_allowed_pdf(
    request: Request,
    url: str = Query(..., min_length=10, max_length=1000),
    inline: bool = False,
    filename: str | None = None,
):
    """Proxy same-origin protegido por allowlist anti-SSRF para PDFs oficiais da PMB."""
    enforce_rate_limit(request, "pdf_download")
    safe_name = _safe_pdf_filename(filename or url)
    return _stream_remote_pdf(url, filename=safe_name, attachment=not inline)


@router.get("/pdf/{document_id}")
def get_pdf(request: Request, document_id: str, download: bool = False):
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id inválido.")
    path = local_pdf_path(doc_id)
    if path:
        filename = _safe_pdf_filename(path.name, fallback_id=doc_id)
        return FileResponse(
            path,
            media_type="application/pdf",
            filename=filename if download else None,
            headers={
                "Cache-Control": "public, max-age=86400",
                "X-Content-Type-Options": "nosniff",
            },
        )

    official = official_source_url(doc_id)
    if official:
        enforce_rate_limit(request, "pdf_download")
        filename = _safe_pdf_filename(official, fallback_id=doc_id)
        return _stream_remote_pdf(
            official,
            filename=filename,
            attachment=download,
        )

    raise HTTPException(status_code=404, detail="Documento não encontrado.")


@router.get("/pdf/{document_id}/status")
def pdf_status(document_id: str) -> dict:
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id inválido.")
    path = local_pdf_path(doc_id)
    official = official_source_url(doc_id)
    streamable = bool(path or official)
    return {
        "document_id": doc_id,
        "mirrored": path is not None,
        "streamable": streamable,
        "bytes": path.stat().st_size if path else None,
        "official_url": official,
        "viewer_url": f"/api/pdf/{doc_id}" if streamable else None,
        "download_url": f"/api/pdf/{doc_id}?download=1" if streamable else None,
    }