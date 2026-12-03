"""Busca lexical com SQLite FTS5."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.indexing.database import connect, db_path

TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ0-9]+")
FTS_SPECIAL = re.compile(r'[^\w]+', re.UNICODE)


def _sanitize_token(token: str) -> str:
    """Remove caracteres que quebram a sintaxe FTS5 (pontos, barras, etc.)."""
    cleaned = FTS_SPECIAL.sub(" ", token).strip()
    parts = [part for part in cleaned.split() if len(part) > 1]
    return " ".join(parts)


def _fts_query(question: str) -> str:
    raw_tokens = TOKEN_RE.findall(question)
    useful: list[str] = []
    for token in raw_tokens:
        cleaned = _sanitize_token(token)
        if len(cleaned) <= 2:
            continue
        # Aspas simples protegem acentos/tokens compostos no MATCH.
        useful.append(f'"{cleaned}"' if " " in cleaned else cleaned)
    if not useful:
        return ""
    # OR aumenta recall nas consultas em linguagem natural da etapa 1.
    return " OR ".join(useful)


def search_lexical(
    question: str,
    *,
    limit: int = 10,
    municipality: str | None = "Bauru",
    edition: int | None = None,
    year: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Retorna chunks ranqueados por relevância FTS5 (bm25 rank)."""
    owns_conn = conn is None
    db = conn or connect(db_path())
    try:
        query = _fts_query(question)
        if not query:
            return []

        clauses = ["chunks_fts MATCH ?"]
        params: list[Any] = [query]

        if municipality:
            clauses.append("c.municipality = ?")
            params.append(municipality)
        if edition is not None:
            clauses.append("c.edition = ?")
            params.append(edition)
        if year:
            clauses.append("c.publication_date LIKE ?")
            params.append(f"{year}%")

        sql = f"""
            SELECT
                c.chunk_id,
                c.document_id,
                c.municipality,
                c.edition,
                c.publication_date,
                c.page_number,
                c.text,
                c.source_url,
                c.extraction_method,
                c.act_type,
                c.act_number,
                c.department,
                c.metadata_confidence,
                c.edition_label,
                c.publication_type,
                d.page_count,
                bm25(chunks_fts) AS rank
            FROM chunks_fts
            JOIN chunks c ON c.rowid = chunks_fts.rowid
            JOIN documents d ON d.document_id = c.document_id
            WHERE {" AND ".join(clauses)}
            ORDER BY rank
            LIMIT ?
        """
        params.append(limit)
        rows = db.execute(sql, params).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["score"] = -float(item.pop("rank"))
            item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
            results.append(item)
        return results
    finally:
        if owns_conn:
            db.close()
