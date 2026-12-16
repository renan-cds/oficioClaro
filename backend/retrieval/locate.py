"""Localizador determinístico — lista páginas por número/protocolo/ato."""

from __future__ import annotations

import os
import re
import sqlite3
from typing import Any

from backend.indexing.database import connect, db_path
from backend.indexing.scope import build_scope_note, partial_corpus_hint
from backend.ingestion.pmb_search import search_pmb_portal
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

        # Fallback: páginas via FTS5 (evita full scan LIKE em bancos com 1.000+ edições).
        tokens = re.findall(r"[A-Za-zÀ-ÿ0-9]+", term.strip())
        if not tokens:
            return hits
        fts_term = f'"{" ".join(tokens)}"'
        muni_chunks = ""
        fallback_params: list[Any] = [fts_term, max(limit * 4, 80)]
        if municipality:
            muni_chunks = "WHERE c.municipality = ?"
            fallback_params.append(municipality)
        fallback_params.append(limit)
        try:
            rows = db.execute(
                f"""
                WITH top_hits AS (
                    SELECT rowid
                    FROM chunks_fts
                    WHERE chunks_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                )
                SELECT DISTINCT
                    c.document_id,
                    c.page_number,
                    d.edition,
                    d.edition_label,
                    c.publication_date,
                    c.source_url,
                    d.page_count,
                    c.text
                FROM top_hits t
                JOIN chunks c ON c.rowid = t.rowid
                JOIN documents d ON d.document_id = c.document_id
                {muni_chunks}
                ORDER BY c.publication_date DESC, c.page_number
                LIMIT ?
                """,
                fallback_params,
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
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


def _pmb_search_enabled() -> bool:
    return os.getenv("OFICIO_PMB_SEARCH", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def _local_to_act(h: dict[str, Any]) -> dict[str, Any]:
    return {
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
        "mirror_source": "local",
    }


def _pmb_to_act(h: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_type": "pmb_hit",
        "act_number": None,
        "title": h.get("title"),
        "act_date": None,
        "publication_date": h.get("publication_date"),
        "edition": h.get("edition"),
        "edition_label": h.get("edition_label"),
        "page_number": h.get("page_number"),
        "page_count": None,
        "excerpt": h.get("excerpt"),
        "document_id": h.get("document_id"),
        "source_url": h.get("source_url"),
        "chunk_ids": [],
        "revoked": None,
        "revocation_note": None,
        "mirror_source": "pmb_portal",
    }


def build_locate_response(
    term: str,
    *,
    limit: int = 50,
    municipality: str | None = "Bauru",
) -> dict[str, Any]:
    """Localizador — usa retrieve() unificado quando a consulta é protocolo."""
    scope = build_scope_note()
    from backend.retrieval.query_router import QueryKind, classify
    from backend.retrieval.retrieve import retrieve

    plan = classify(term)
    if plan.kind == QueryKind.PROTOCOL:
        bag = retrieve(
            term, limit=limit, municipality=municipality, plan=plan
        )
        acts = []
        for ev in bag.get("evidences") or []:
            acts.append(
                {
                    "act_type": ev.get("act_type") or "pmb_hit",
                    "act_number": None,
                    "title": ev.get("title"),
                    "act_date": None,
                    "publication_date": ev.get("publication_date"),
                    "edition": ev.get("edition"),
                    "edition_label": ev.get("edition_label"),
                    "page_number": ev.get("page_number"),
                    "page_count": ev.get("page_count"),
                    "excerpt": ev.get("text") or ev.get("excerpt"),
                    "document_id": ev.get("document_id"),
                    "source_url": ev.get("pdf_url") or ev.get("source_url"),
                    "chunk_ids": [ev.get("chunk_id")] if ev.get("chunk_id") else [],
                    "revoked": None,
                    "revocation_note": None,
                    "mirror_source": "pmb_portal"
                    if ev.get("provenance") == "pmb"
                    else "local",
                    "provenance": ev.get("provenance") or "pmb",
                }
            )
        pmb_n = int(bag.get("pmb_after_filter") or 0)
        local_n = int(bag.get("local_hit_count") or 0)
        if not acts:
            return {
                "status": "not_found",
                "answer": (
                    f"Nenhum resultado para “{term.strip()}” nas fontes "
                    f"disponíveis. {partial_corpus_hint()}"
                ),
                "acts": [],
                "confidence": "none",
                "refusal_reason": bag.get("refusal_reason") or "no_evidence",
                "scope_note": scope,
                "clarification_prompt": None,
                "mode": "locator",
                "pmb_hit_count": pmb_n,
                "local_hit_count": local_n,
                "sources_used": bag.get("sources_used", []),
                "match_policy": bag.get("match_policy"),
            }
        n = len(acts)
        plural = n != 1
        return {
            "status": "ambiguous" if plural else "found",
            "answer": "",
            "acts": acts,
            "confidence": "high",
            "refusal_reason": None,
            "scope_note": scope,
            "clarification_prompt": (
                "Abra cada PDF oficial para confirmar o contexto." if plural else None
            ),
            "mode": "locator_pmb" if "pmb_portal" in bag.get("sources_used", []) else "locator",
            "pmb_hit_count": pmb_n or n,
            "local_hit_count": local_n,
            "sources_used": bag.get("sources_used", []),
            "match_policy": bag.get("match_policy"),
        }

    # Termo não-protocolo: comportamento anterior (PMB + local)
    local_hits = locate_hits(term, limit=limit, municipality=municipality)
    local_acts = [_local_to_act(h) for h in local_hits]

    pmb_payload: dict[str, Any] | None = None
    pmb_acts: list[dict[str, Any]] = []
    if _pmb_search_enabled():
        pmb_payload = search_pmb_portal(term)
        if pmb_payload.get("status") == "ok":
            pmb_acts = [_pmb_to_act(h) for h in pmb_payload.get("hits", [])[:limit]]

    acts = pmb_acts if pmb_acts else local_acts
    pmb_n = len(pmb_acts)
    local_n = len(local_acts)

    if not acts:
        pmb_err = ""
        if pmb_payload and pmb_payload.get("status") == "unavailable":
            pmb_err = " Fonte adicional temporariamente indisponível."
        return {
            "status": "not_found",
            "answer": (
                f"Nenhum resultado para “{term.strip()}” nas fontes disponíveis."
                f"{pmb_err} {partial_corpus_hint()}"
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "no_evidence",
            "scope_note": scope,
            "clarification_prompt": None,
            "mode": "locator",
            "pmb_hit_count": 0,
            "local_hit_count": 0,
            "sources_used": [],
            "match_policy": None,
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
        "answer": "",
        "acts": acts,
        "confidence": "high" if pmb_n else ("medium" if not proto else "low"),
        "refusal_reason": None,
        "scope_note": scope,
        "clarification_prompt": (
            "Abra cada PDF oficial para confirmar o contexto."
            if plural
            else None
        ),
        "mode": "locator_pmb" if pmb_n else "locator",
        "pmb_hit_count": pmb_n,
        "local_hit_count": local_n,
        "sources_used": (["pmb_portal"] if pmb_n else [])
        + (["local_index"] if local_n else []),
        "match_policy": "protocol_parity" if pmb_n else "local_locate",
    }