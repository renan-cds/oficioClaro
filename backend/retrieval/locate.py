"""Localizador determinístico — lista páginas por número/protocolo/ato."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.indexing.database import connect, db_path
from backend.indexing.scope import build_scope_note, partial_corpus_hint
from backend.processing.identifiers import normalize_lookup_term
from backend.retrieval.query_parse import is_protocol_number_query

_SNIP = 380


def _excerpt(text: str, term: str, limit: int = _SNIP) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    pos = compact.lower().find(term.lower())
    if pos >= 0:
        start = max(0, pos - limit // 3)
        snippet = compact[start : start + limit].strip()
        if start > 0:
            snippet = "…" + snippet
        if start + limit < len(compact):
            snippet = snippet.rstrip() + "…"
        return snippet
    return compact[: limit - 1].rstrip() + "…"


def _page_text(
    db: sqlite3.Connection, document_id: str, page_number: int
) -> str:
    row = db.execute(
        """
        SELECT text FROM chunks
        WHERE document_id = ? AND page_number = ?
        ORDER BY chunk_id
        LIMIT 1
        """,
        (document_id, page_number),
    ).fetchone()
    return (row["text"] if row else "") or ""


def locate_hits(
    term: str,
    *,
    limit: int = 50,
    municipality: str | None = "Bauru",
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    lookup = normalize_lookup_term(term)
    if not lookup:
        return []

    owns = conn is None
    db = conn or connect(db_path())
    try:
        has_ids = bool(
            db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='identifiers'"
            ).fetchone()
        )
        params: list[Any] = [lookup]
        where_muni = ""
        if municipality:
            where_muni = " AND d.municipality = ?"
            params.append(municipality)
        params.append(limit)

        hits: list[dict[str, Any]] = []

        if has_ids:
            rows = db.execute(
                f"""
                SELECT DISTINCT
                    i.document_id,
                    i.page_number,
                    i.kind,
                    i.value_raw,
                    d.edition,
                    d.edition_label,
                    d.publication_date,
                    d.source_url,
                    d.page_count
                FROM identifiers i
                JOIN documents d ON d.document_id = i.document_id
                WHERE i.value_norm = ?{where_muni}
                ORDER BY d.publication_date DESC, i.page_number
                LIMIT ?
                """,
                params,
            ).fetchall()
            for row in rows:
                item = dict(row)
                text = _page_text(db, item["document_id"], item["page_number"])
                item["text"] = text
                item["excerpt"] = _excerpt(text, term)
                item["pdf_url"] = (
                    f"{item['source_url']}#page={item['page_number']}"
                )
                hits.append(item)

        if hits:
            return hits

        # Fallback: páginas via chunks (índice sem identifiers, ex. antes do reindex).
        like = f"%{term.strip()}%"
        muni_chunks = ""
        fallback_params: list[Any] = [like]
        if municipality:
            muni_chunks = " AND c.municipality = ?"
            fallback_params.append(municipality)
        fallback_params.append(limit)
        rows = db.execute(
            f"""
            SELECT DISTINCT
                c.document_id,
                c.page_number,
                d.edition,
                d.edition_label,
                c.publication_date,
                c.source_url,
                d.page_count,
                c.text
            FROM chunks c
            JOIN documents d ON d.document_id = c.document_id
            WHERE c.text LIKE ?{muni_chunks}
            ORDER BY c.publication_date DESC, c.page_number
            LIMIT ?
            """,
            fallback_params,
        ).fetchall()
        for row in rows:
            item = dict(row)
            item["kind"] = "text_match"
            item["value_raw"] = term.strip()
            item["excerpt"] = _excerpt(item.get("text") or "", term)
            item["pdf_url"] = (
                f"{item['source_url']}#page={item['page_number']}"
            )
            hits.append(item)
        return hits
    finally:
        if owns:
            db.close()


def locate_as_evidences(
    term: str,
    *,
    limit: int = 50,
    municipality: str | None = "Bauru",
) -> list[dict[str, Any]]:
    """Formato compatível com retrieval / resposta determinística."""
    evidences: list[dict[str, Any]] = []
    for hit in locate_hits(term, limit=limit, municipality=municipality):
        evidences.append(
            {
                "chunk_id": f"loc|{hit['document_id']}|{hit['page_number']}",
                "document_id": hit["document_id"],
                "municipality": municipality or "Bauru",
                "edition": hit.get("edition"),
                "edition_label": hit.get("edition_label"),
                "publication_date": hit.get("publication_date"),
                "page_number": hit["page_number"],
                "text": hit.get("text") or hit.get("excerpt") or "",
                "source_url": hit.get("source_url"),
                "extraction_method": "locator",
                "act_type": None,
                "act_number": hit.get("value_raw")
                if hit.get("kind") == "act_number"
                else None,
                "department": None,
                "metadata_confidence": "high",
                "publication_type": "DO",
                "page_count": hit.get("page_count"),
                "score": 100.0,
                "pdf_url": hit.get("pdf_url"),
            }
        )
    return evidences


def build_locate_response(
    term: str,
    *,
    limit: int = 50,
    municipality: str | None = "Bauru",
) -> dict[str, Any]:
    scope = build_scope_note()
    hits = locate_hits(term, limit=limit, municipality=municipality)
    acts = [
        {
            "act_type": h.get("kind"),
            "act_number": h.get("value_raw")
            if h.get("kind") == "act_number"
            else None,
            "title": None,
            "act_date": None,
            "publication_date": h.get("publication_date"),
            "edition": h.get("edition"),
            "edition_label": h.get("edition_label"),
            "page_number": h.get("page_number"),
            "page_count": h.get("page_count"),
            "excerpt": h.get("excerpt"),
            "document_id": h.get("document_id"),
            "source_url": h.get("pdf_url"),
            "chunk_ids": [],
            "revoked": None,
            "revocation_note": None,
        }
        for h in hits
    ]
    if not acts:
        return {
            "status": "not_found",
            "answer": (
                f"Nenhuma página no espelho local contém o termo “{term.strip()}”. "
                f"{partial_corpus_hint()}"
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "no_evidence",
            "scope_note": scope,
            "clarification_prompt": (
                "Confira o número ou use o portal oficial da PMB com o mesmo termo."
            ),
            "mode": "locator",
        }

    n = len(acts)
    plural = n != 1
    proto = is_protocol_number_query(term)
    label = (
        f"número de processo/protocolo {term.strip()}"
        if proto
        else f"termo “{term.strip()}”"
    )
    return {
        "status": "ambiguous" if plural else "found",
        "answer": (
            f"{'Foram' if plural else 'Foi'} localizada{'s' if plural else ''} "
            f"{n} página{'s' if plural else ''} com {label} no espelho do DOM. "
            f"{partial_corpus_hint()}"
        ),
        "acts": acts,
        "confidence": "medium" if not proto else "low",
        "refusal_reason": None,
        "scope_note": scope,
        "clarification_prompt": (
            "Abra cada PDF oficial para confirmar o contexto da ocorrência."
            if plural
            else None
        ),
        "mode": "locator",
    }