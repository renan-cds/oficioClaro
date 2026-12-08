"""Timeline de menções por pessoa (B8) + ortografia leve (B9)."""

from __future__ import annotations

import sqlite3
import unicodedata
from typing import Any

from backend.indexing.database import connect, db_path
from backend.indexing.name_index import lookup_docs_for_tokens
from backend.retrieval.hybrid_search import search_hybrid
from backend.retrieval.match_policy import distinctive_tokens, normalize
from backend.retrieval.query_router import QueryKind, classify


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            ins = cur[j - 1] + 1
            delete = prev[j] + 1
            sub = prev[j - 1] + (0 if ca == cb else 1)
            cur.append(min(ins, delete, sub))
        prev = cur
    return prev[-1]


def expand_name_tokens(tokens: list[str]) -> list[str]:
    """B9: até 1 erro de digitação por token contra vocabulário do índice."""
    if not tokens:
        return tokens
    conn = connect(db_path())
    try:
        vocab = {
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT token FROM name_mentions LIMIT 8000"
            )
        }
    finally:
        conn.close()
    expanded: list[str] = []
    for t in tokens:
        expanded.append(t)
        if len(t) < 5:
            continue
        for v in vocab:
            if abs(len(v) - len(t)) > 1:
                continue
            if _levenshtein(t, v) == 1:
                expanded.append(v)
                break
    return list(dict.fromkeys(expanded))


def build_person_timeline(
    query: str,
    *,
    limit: int = 50,
    municipality: str | None = "Bauru",
) -> dict[str, Any]:
    plan = classify(query)
    if plan.kind == QueryKind.PROTOCOL:
        return {
            "status": "needs_clarification",
            "answer": "",
            "acts": [],
            "query_kind": plan.kind.value,
        }
    tokens = distinctive_tokens(query)
    if len(tokens) < 2:
        return {
            "status": "needs_clarification",
            "answer": "",
            "acts": [],
            "query_kind": plan.kind.value,
        }
    search_tokens = expand_name_tokens(tokens)
    conn = connect(db_path())
    try:
        doc_ids = lookup_docs_for_tokens(conn, search_tokens, limit=120)
    finally:
        conn.close()
    if not doc_ids:
        evidences = search_hybrid(query, limit=limit, fast_search=True)
    else:
        # Preferir documentos do name_mentions; hybrid preenche o resto.
        evidences = search_hybrid(query, limit=limit, fast_search=True)
        doc_set = set(doc_ids)
        evidences.sort(
            key=lambda e: (
                0 if (e.get("document_id") in doc_set) else 1,
                -(e.get("score") or 0),
            )
        )
    acts: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None]] = set()
    for ev in evidences[:limit]:
        key = (ev.get("document_id") or "", ev.get("page_number"))
        if key in seen:
            continue
        seen.add(key)
        acts.append(
            {
                "act_type": ev.get("act_type"),
                "act_number": ev.get("act_number"),
                "publication_date": ev.get("publication_date"),
                "edition": ev.get("edition"),
                "edition_label": ev.get("edition_label"),
                "page_number": ev.get("page_number"),
                "excerpt": (ev.get("text") or "")[:420],
                "document_id": ev.get("document_id"),
                "source_url": ev.get("source_url"),
                "provenance": "local",
            }
        )
    status = "found" if len(acts) == 1 else ("ambiguous" if acts else "not_found")
    return {
        "status": status,
        "answer": "",
        "acts": acts,
        "hit_count": len(acts),
        "mode": "person_timeline",
        "query_kind": plan.kind.value,
        "sources_used": ["name_mentions", "local_index"],
    }