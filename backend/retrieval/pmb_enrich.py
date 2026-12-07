"""Enriquece hits PMB com texto do PDF/JSON espelhado (R$ 0)."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from backend.paths import EXTRACTED_DIR, RAW_DIR
from backend.retrieval.match_policy import (
    distinctive_tokens,
    excerpt_from_text,
    text_matches_policy,
)

logger = logging.getLogger(__name__)

def enrich_enabled() -> bool:
    return os.getenv("OFICIO_PMB_ENRICH", "1").strip().lower() not in (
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
    path = EXTRACTED_DIR / f"{document_id}.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return list(data.get("pages") or [])


def _scan_pdf_pages(document_id: str, *, max_pages: int = 80) -> list[dict[str, Any]]:
    pdf = RAW_DIR / f"{document_id}.pdf"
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
    for page in pages:
        text = page.get("text") or ""
        if text_matches_policy(query, text):
            return page
    # âncora longa (sobrenome) se strict parcial
    anchors = distinctive_tokens(query)
    if not anchors:
        return None
    anchor = max(anchors, key=len)
    if len(anchor) < 5:
        return None
    for page in pages:
        text = (page.get("text") or "").lower()
        if anchor in text and all(
            t in text for t in anchors if len(t) >= 4
        ):
            return page
    return None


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
        pages = _scan_pdf_pages(doc_id)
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
    base = url.split("#")[0]
    if page_number:
        enriched["source_url"] = f"{base}#page={page_number}"
    return enriched


def enrich_pmb_hits(
    query: str,
    hits: list[dict[str, Any]],
    *,
    max_scan: int = 15,
) -> list[dict[str, Any]]:
    """Percorre hits crus do portal e devolve só os que passam no match após enrich."""
    if not enrich_enabled() or not hits:
        return []
    found: list[dict[str, Any]] = []
    for hit in hits[:max_scan]:
        # Já casa no HTML?
        body = f"{hit.get('excerpt') or ''} {hit.get('title') or ''}"
        if text_matches_policy(query, body):
            found.append(hit)
            continue
        enriched = enrich_hit_from_local(query, hit)
        if enriched:
            found.append(enriched)
            logger.info(
                "pmb_enrich ok doc=%s page=%s",
                enriched.get("document_id"),
                enriched.get("page_number"),
            )
    return found
