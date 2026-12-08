"""Varredura do espelho local (JSON extraído) quando o portal falha."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from backend.paths import EXTRACTED_DIR
from backend.retrieval.match_policy import (
    COMMON_NAME_TOKENS,
    distinctive_tokens,
    excerpt_from_text,
    has_legal_context,
    legal_stem,
    query_generic_tokens,
    score_hit,
    text_matches_policy,
)
from backend.retrieval.pmb_enrich import find_matching_page

logger = logging.getLogger(__name__)


def mirror_scan_enabled() -> bool:
    return os.getenv("OFICIO_LOCAL_MIRROR_SCAN", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def _pick_needle(tokens: list[str]) -> bytes:
    """Pré-filtro em bytes: prenome/token incomum, não 'santos'/'costa'."""
    for token in tokens:
        if len(token) >= 4 and token not in COMMON_NAME_TOKENS:
            return token.encode("utf-8")
    return tokens[0].encode("utf-8")


def scan_extracted_for_query(
    query: str,
    *,
    max_docs: int = 500,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """
    Percorre JSONs em data/extracted procurando página que case a política.
    Usa o primeiro token distintivo como pré-filtro barato (ex.: 'renan').

    Cobre documentos já extraídos mas ainda fora do índice FTS — crítico para
    devolver várias citações do mesmo nome.
    """
    if not mirror_scan_enabled():
        return []
    tokens = distinctive_tokens(query)
    if not tokens:
        return []
    generics = query_generic_tokens(query)
    # Com ato jurídico (exoneração…), 1–3 hits bastam; evita varrer 200+ JSONs.
    want = max(1, min(50, limit))
    if generics:
        want = min(want, 3)
    needle = _pick_needle(tokens)
    legal_needles = [
        legal_stem(g).encode("utf-8")
        for g in generics
        if len(legal_stem(g)) >= 5
    ]
    hits: list[dict[str, Any]] = []
    # I3: candidatos via name_mentions (evita varrer 400 JSON).
    candidate_ids: list[str] = []
    try:
        from backend.indexing.database import connect, db_path, init_schema
        from backend.indexing.name_index import lookup_docs_for_tokens

        db = connect(db_path())
        try:
            init_schema(db)
            candidate_ids = lookup_docs_for_tokens(db, tokens, limit=max_docs)
        finally:
            db.close()
    except Exception:  # noqa: BLE001
        candidate_ids = []

    if candidate_ids:
        paths = [
            EXTRACTED_DIR / f"{doc_id}.json"
            for doc_id in candidate_ids
            if (EXTRACTED_DIR / f"{doc_id}.json").is_file()
        ]
    else:
        paths = sorted(EXTRACTED_DIR.glob("dom_*.json"), reverse=True)

    scanned = 0
    needle_hits = 0
    parse_cap = min(max_docs, 80 if generics else max_docs)
    for path in paths:
        if scanned >= max(max_docs * 4, 2000):
            break
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        scanned += 1
        raw_l = raw.lower()
        if not candidate_ids:
            if needle not in raw_l and needle not in raw:
                continue
        if legal_needles and not any(stem in raw_l for stem in legal_needles):
            continue
        needle_hits += 1
        if needle_hits > parse_cap:
            break
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        pages = list(data.get("pages") or [])
        page = find_matching_page(query, pages)
        if not page:
            continue
        text = page.get("text") or ""
        if not text_matches_policy(query, text, strict=True):
            continue
        if not has_legal_context(query, text):
            # Sem ato pedido na query → has_legal_context True; com ato, exige.
            continue
        doc_id = data.get("document_id") or path.stem
        url = data.get("source_url") or ""
        page_number = page.get("page_number")
        if url and page_number:
            url = f"{url.split('#')[0]}#page={page_number}"
        hits.append(
            {
                "rank": len(hits) + 1,
                "title": data.get("edition_label")
                or f"DO {data.get('edition') or doc_id}",
                "excerpt": excerpt_from_text(text, query),
                "source_url": url,
                "page_number": page_number,
                "document_id": doc_id,
                "enriched": True,
                "enrichment_source": "local_extracted",
                "match_score": score_hit(query, text),
                "municipality": data.get("municipality") or "Bauru",
                "publication_date": data.get("publication_date"),
                "edition": data.get("edition"),
                "text": text,
            }
        )
        if len(hits) >= want:
            break
    hits.sort(key=lambda h: float(h.get("match_score") or 0), reverse=True)
    logger.info(
        "local_mirror_scan q=%r candidates=%s scanned=%s needle_hits=%s kept=%s",
        query[:60],
        len(candidate_ids),
        scanned,
        needle_hits,
        len(hits),
    )
    return hits[:want]
