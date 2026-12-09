"""Enriquece hits PMB com texto do PDF/JSON espelhado (R$ 0)."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

from backend.api.safe_paths import safe_data_file, sanitize_document_id
from backend.api.url_allowlist import is_allowed_pdf_url
from backend.paths import EXTRACTED_DIR, RAW_DIR
from backend.retrieval.match_policy import (
    excerpt_from_text,
    has_legal_context,
    score_hit,
    text_matches_policy,
)

logger = logging.getLogger(__name__)

def enrich_enabled() -> bool:
    return os.getenv("OFICIO_PMB_ENRICH", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def enrich_download_enabled() -> bool:
    """Baixa PDF oficial sob demanda se não estiver em data/raw (R$ 0, limite baixo)."""
    return os.getenv("OFICIO_PMB_ENRICH_DOWNLOAD", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def document_id_from_pdf_url(url: str) -> str | None:
    path = unquote(urlparse(url).path)
    name = Path(path).name
    m2 = re.search(r"do_(\d{8})_especial_(\d+)\.pdf", name, re.I)
    if m2:
        return f"dom_{m2.group(1)}_especial_{m2.group(2)}"
    m3 = re.search(r"do_(\d{8})_(\d+)\.pdf", name, re.I)
    if m3:
        return f"dom_{m3.group(1)}_{m3.group(2)}"
    return None


def _load_extracted_pages(document_id: str) -> list[dict[str, Any]]:
    path = safe_data_file(EXTRACTED_DIR, document_id, ".json")
    if path is None or not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return list(data.get("pages") or [])


def _fetch_allowed_pdf(url: str):
    """GET https só em hosts allowlist; revalida cada redirect (anti-SSRF)."""
    import httpx

    current = url.split("#")[0].split("?")[0]
    with httpx.Client(timeout=90.0, follow_redirects=False) as client:
        for _ in range(5):
            if not is_allowed_pdf_url(current):
                logger.warning("enrich blocked URL (allowlist/SSRF): %s", current)
                return None
            resp = client.get(current)
            if resp.is_redirect:
                loc = resp.headers.get("location")
                if not loc:
                    return None
                current = urljoin(current, loc)
                continue
            resp.raise_for_status()
            return resp
    return None


def _ensure_pdf(document_id: str, url: str) -> Path | None:
    doc_id = sanitize_document_id(document_id)
    pdf = safe_data_file(RAW_DIR, doc_id or "", ".pdf") if doc_id else None
    if pdf is None:
        return None
    if pdf.is_file():
        return pdf
    if not enrich_download_enabled():
        return None
    if not is_allowed_pdf_url(url.split("#")[0]):
        logger.warning("enrich skip download — URL fora da allowlist: %s", url)
        return None
    try:
        import httpx  # noqa: F401
    except ImportError:
        return None
    try:
        resp = _fetch_allowed_pdf(url)
        if resp is None:
            return None
        if not resp.content.startswith(b"%PDF"):
            return None
        # Limite defensivo (~25 MiB) para não encher o volume.
        if len(resp.content) > 25 * 1024 * 1024:
            logger.warning("enrich PDF too large for %s", doc_id)
            return None
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(resp.content)
        logger.info("enrich downloaded %s (%s bytes)", doc_id, len(resp.content))
        return pdf
    except Exception as exc:  # noqa: BLE001
        logger.warning("enrich download fail %s: %s", doc_id, exc)
        return None


def _scan_pdf_pages(
    document_id: str,
    *,
    url: str | None = None,
    max_pages: int = 80,
) -> list[dict[str, Any]]:
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        return []
    pdf = safe_data_file(RAW_DIR, doc_id, ".pdf")
    if pdf is None:
        return []
    if not pdf.is_file() and url:
        pdf_path = _ensure_pdf(doc_id, url)
        if not pdf_path:
            return []
        pdf = pdf_path
    if not pdf.is_file():
        return []
    try:
        import fitz
    except ImportError:
        return []
    pages: list[dict[str, Any]] = []
    try:
        with fitz.open(pdf) as doc:
            for index in range(min(doc.page_count, max_pages)):
                text = doc.load_page(index).get_text("text") or ""
                pages.append({"page_number": index + 1, "text": text})
    except Exception as exc:  # noqa: BLE001
        logger.warning("enrich pdf fail %s: %s", document_id, exc)
        return []
    return pages


def find_matching_page(
    query: str, pages: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Só aceita página se TODOS os distintivos aparecerem; prefere ato jurídico."""
    best: dict[str, Any] | None = None
    best_score = -1.0
    for page in pages:
        text = page.get("text") or ""
        if not text_matches_policy(query, text, strict=True):
            continue
        scored = score_hit(query, text)
        if scored > best_score:
            best = page
            best_score = scored
    return best


def enrich_hit_from_local(query: str, hit: dict[str, Any]) -> dict[str, Any] | None:
    """
    Se o trecho HTML não basta, tenta JSON extraído ou PDF em data/raw.
    Retorna hit enriquecido ou None.
    """
    url = hit.get("source_url") or ""
    doc_id = document_id_from_pdf_url(url)
    if not doc_id:
        return None
    pages = _load_extracted_pages(doc_id)
    if not pages:
        pages = _scan_pdf_pages(doc_id, url=url)
    if not pages:
        return None
    page = find_matching_page(query, pages)
    if not page:
        return None
    text = page.get("text") or ""
    page_number = page.get("page_number")
    enriched = dict(hit)
    enriched["excerpt"] = excerpt_from_text(text, query)
    enriched["page_number"] = page_number
    enriched["document_id"] = doc_id
    enriched["enriched"] = True
    enriched["enrichment_source"] = "local_mirror"
    enriched["match_score"] = score_hit(query, text)
    enriched["has_legal_context"] = has_legal_context(query, text)
    # Guarda recorte amplo para o pós-filtro não depender só do excerpt curto.
    enriched["match_text"] = text
    base = url.split("#")[0]
    if page_number:
        enriched["source_url"] = f"{base}#page={page_number}"
    return enriched


def enrich_pmb_hits(
    query: str,
    hits: list[dict[str, Any]],
    *,
    max_scan: int = 12,
    max_downloads: int = 8,
) -> list[dict[str, Any]]:
    """Percorre hits crus do portal e devolve só os que passam no match após enrich."""
    if not enrich_enabled() or not hits:
        return []
    found: list[dict[str, Any]] = []
    downloads = 0
    for hit in hits[:max_scan]:
        # Já casa no HTML?
        body = f"{hit.get('excerpt') or ''} {hit.get('title') or ''}"
        if text_matches_policy(query, body, strict=True):
            found.append(hit)
            continue
        doc_id = document_id_from_pdf_url(hit.get("source_url") or "")
        will_download = bool(
            doc_id
            and enrich_download_enabled()
            and not (RAW_DIR / f"{doc_id}.pdf").is_file()
            and not (EXTRACTED_DIR / f"{doc_id}.json").is_file()
        )
        if will_download and downloads >= max_downloads:
            continue
        enriched = enrich_hit_from_local(query, hit)
        if will_download:
            downloads += 1
        if enriched:
            found.append(enriched)
            logger.info(
                "pmb_enrich ok doc=%s page=%s score=%.3f",
                enriched.get("document_id"),
                enriched.get("page_number"),
                score_hit(
                    query,
                    f"{enriched.get('excerpt') or ''} {enriched.get('title') or ''}",
                ),
            )
    if not found:
        return []

    def _hit_text(h: dict[str, Any]) -> str:
        return (
            h.get("match_text")
            or f"{h.get('excerpt') or ''} {h.get('title') or ''}"
        )

    # Se a query pede um ato (exoneração…) e algum hit traz esse contexto,
    # descarta listagens que só repetem o nome.
    with_act = [h for h in found if has_legal_context(query, _hit_text(h))]
    pool = with_act or found
    pool.sort(
        key=lambda h: float(
            h.get("match_score")
            if h.get("match_score") is not None
            else score_hit(query, _hit_text(h))
        ),
        reverse=True,
    )
    # Não vazar texto integral da página na resposta da API.
    cleaned: list[dict[str, Any]] = []
    for h in pool:
        row = dict(h)
        row.pop("match_text", None)
        cleaned.append(row)
    return cleaned
