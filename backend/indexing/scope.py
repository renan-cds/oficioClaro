"""Escopo efetivo do índice para respostas ao usuário."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.indexing.database import connect, db_path


def list_indexed_document_ids(conn: sqlite3.Connection | None = None) -> list[str]:
    owns = conn is None
    db = conn or connect(db_path())
    try:
        rows = db.execute(
            "SELECT document_id FROM documents ORDER BY publication_date DESC, document_id"
        ).fetchall()
        return [row["document_id"] for row in rows]
    finally:
        if owns:
            db.close()


def build_scope_note(conn: sqlite3.Connection | None = None) -> str:
    ids = list_indexed_document_ids(conn)
    if not ids:
        return "DOM Bauru — nenhuma edição indexada neste ambiente."
    joined = ", ".join(ids)
    return f"DOM Bauru — edições indexadas: {joined}"