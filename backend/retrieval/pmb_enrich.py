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
from backend.ingestion.pmb_proxy import build_pmb_client, pmb_proxy_config
from backend.ingestion.pmb_search import extract_pdf_url_metadata
from backend.paths import EXTRACTED_DIR, RAW_DIR
from backend.retrieval.match_policy import (
    excerpt_from_text,
    has_legal_context,
    score_hit,
    text_matches_policy,
)

logger = logging.getLogger(__name__)


def _should_resolve_dns() -> bool:
    if os.getenv("OFICIO_ALLOWLIST_SKIP_DNS", "").strip().lower() in (
        "1",
        "true",
        "yes",
    ):
        return False
    proxy_url, _ = pmb_proxy_config()
    return not bool(proxy_url)


def enrich_enabled() -> bool:
    return os.getenv("OFICIO_PMB_ENRICH", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def enrich_download_enabled() -> bool:
    """Baixa PDF oficial sob demanda (em memória por padrão) se não estiver em data/raw."""
    return os.getenv("OFICIO_PMB_ENRICH_DOWNLOAD", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def _persist_disk_enabled() -> bool:
    return os.getenv("OFICIO_PMB_ENRICH_CACHE_DISK", "0").strip().lower() in (
        "1",
        "true",
        "yes",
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


def _fetch_allowed_pdf(url: str, *, timeout: float = 30.0):
    """GET https só em hosts allowlist via build_pmb_client(); revalida cada redirect (anti-SSRF)."""
    current = url.split("#")[0].split("?")[0]
    resolve_dns = _should_resolve_dns()
    with build_pmb_client(timeout=timeout, follow_redirects=False) as client:
        for _ in range(5):
            if not is_allowed_pdf_url(current, resolve_dns=resolve_dns):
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


def _fetch_pdf_bytes(
    url: str,
    *,
    max_bytes: int = 25 * 1024 * 1024,
    timeout: float = 30.0,
) -> bytes | None:
    if not enrich_download_enabled():
        return None
    clean = url.split("#")[0]
    if not is_allowed_pdf_url(clean, resolve_dns=_should_resolve_dns()):
        logger.warning("enrich skip download — URL fora da allowlist: %s", url)
        return None
    try:
        resp = _fetch_allowed_pdf(clean, timeout=timeout)
        if resp is None:
            return None
        content = resp.content or b""
        if not content.startswith(b"%PDF"):
            return None
        if len(content) > max_bytes:
            logger.warning("enrich PDF too large (%s bytes) for %s", len(content), url)
            return None
        return content
    except Exception as exc:  # noqa: BLE001
        logger.warning("enrich download fail %s: %s", url, exc)
        return None


def _ensure_pdf(document_id: str, url: str) -> Path | None:
    doc_id = sanitize_document_id(document_id)
    pdf = safe_data_file(RAW_DIR, doc_id or "", ".pdf") if doc_id else None
    if pdf is None:
        return None
    if pdf.is_file():
        return pdf
    content = _fetch_pdf_bytes(url)
    if not content:
        return None
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(content)
    logger.info("enrich downloaded %s (%s bytes)", doc_id, len(content))
    return pdf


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
    try:
        import fitz
    except ImportError:
        return []

    pdf_bytes: bytes | None = None
    if not pdf.is_file():
        if not url or not enrich_download_enabled():
            return []
        if _persist_disk_enabled():
            disk_pdf = _ensure_pdf(doc_id, url)
            if not disk_pdf:
                return []
            pdf = disk_pdf
        else:
            pdf_bytes = _fetch_pdf_bytes(url)
            if not pdf_bytes:
                return []

    pages: list[dict[str, Any]] = []
    try:
        doc_ctx = (
            fitz.open(stream=pdf_bytes, filetype="pdf")
            if pdf_bytes is not None
            else fitz.open(pdf)
        )
        with doc_ctx as doc:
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
    Se o trecho HTML não basta, tenta JSON extraído, PDF em data/raw ou leitura em memória via proxy.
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
    meta = extract_pdf_url_metadata(url, label=hit.get("title") or "")
    enriched = dict(hit)
    enriched["excerpt"] = excerpt_from_text(text, query)
    enriched["page_number"] = page_number
    enriched["document_id"] = doc_id
    if not enriched.get("publication_date") and meta["publication_date"]:
        enriched["publication_date"] = meta["publication_date"]
    if enriched.get("edition") is None and meta["edition"] is not None:
        enriched["edition"] = meta["edition"]
    if enriched.get("edition_label") is None and meta["edition_label"] is not None:
        enriched["edition_label"] = meta["edition_label"]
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
