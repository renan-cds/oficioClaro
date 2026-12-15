"""Índice invertido leve: token distintivo → documentos/páginas."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.retrieval.match_policy import (
    COMMON_NAME_TOKENS,
    GENERIC_LEGAL,
    STOPWORDS,
    normalize,
)

TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ]{4,}")


def ensure_name_mentions_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS name_mentions (
            token TEXT NOT NULL,
            document_id TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            PRIMARY KEY (token, document_id, page_number)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_name_mentions_token ON name_mentions(token)"
    )


def _indexable_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for raw in TOKEN_RE.findall(text or ""):
        t = normalize(raw)
        if len(t) < 4:
            continue
        if t in STOPWORDS or t in GENERIC_LEGAL:
            continue
        out.add(t)
    return out


def replace_name_mentions_for_document(
    conn: sqlite3.Connection,
    document_id: str,
    pages: list[dict[str, Any]],
) -> int:
    """Reindexa menções de um documento a partir das páginas extraídas."""
    ensure_name_mentions_schema(conn)
    conn.execute("DELETE FROM name_mentions WHERE document_id = ?", (document_id,))
    rows: list[tuple[str, str, int]] = []
    for page in pages:
        page_number = int(page.get("page_number") or 0)
        if page_number <= 0:
            continue
        for token in _indexable_tokens(page.get("text") or ""):
            rows.append((token, document_id, page_number))
    if rows:
        conn.executemany(
            """
            INSERT OR IGNORE INTO name_mentions(token, document_id, page_number)
            VALUES (?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def _lookup_docs_via_fts(
    conn: sqlite3.Connection,
    tokens: list[str],
    *,
    limit: int = 80,
) -> list[str]:
    clean = [re.sub(r"[^a-z0-9]", "", t) for t in tokens if t]
    clean = [t for t in clean if len(t) >= 4]
    if not clean:
        return []
    fts_query = " AND ".join(clean[:4])
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT document_id
            FROM chunks_fts
            WHERE chunks_fts MATCH ?
            ORDER BY document_id DESC
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()
    except sqlite3.Error:
        return []
    return [str(r[0] if not hasattr(r, "keys") else r["document_id"]) for r in rows]


def lookup_docs_for_tokens(
    conn: sqlite3.Connection,
    tokens: list[str],
    *,
    limit: int = 80,
) -> list[str]:
    """
    Documentos que contêm os tokens (preferência: todos; senão o menos comum).
    Usa chunks_fts como fallback quando name_mentions estiver vazia (banco compacto).
    """
    ensure_name_mentions_schema(conn)
    clean = [normalize(t) for t in tokens if t and len(t) >= 4]
    if not clean:
        return []
    # Prefere tokens pouco comuns (não santos/costa).
    ranked = sorted(clean, key=lambda t: (t in COMMON_NAME_TOKENS, len(t)))
    primary = ranked[0]
    rows = conn.execute(
        """
        SELECT DISTINCT document_id
        FROM name_mentions
        WHERE token = ?
        ORDER BY document_id DESC
        LIMIT ?
        """,
        (primary, limit),
    ).fetchall()
    docs = [str(r[0] if not hasattr(r, "keys") else r["document_id"]) for r in rows]
    if not docs:
        return _lookup_docs_via_fts(conn, ranked, limit=limit)
    if len(clean) < 2:
        return docs
    # Filtra docs que também tenham os demais distintivos (quando existirem no índice).
    others = [t for t in clean if t != primary][:3]
    kept: list[str] = []
    for doc_id in docs:
        ok = True
        for token in others:
            hit = conn.execute(
                """
                SELECT 1 FROM name_mentions
                WHERE document_id = ? AND token = ?
                LIMIT 1
                """,
                (doc_id, token),
            ).fetchone()
            if not hit:
                ok = False
                break
        if ok:
            kept.append(doc_id)
    return kept or docs
