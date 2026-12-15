"""SQLite + FTS5 para metadados e busca lexical."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from backend.paths import INDEX_DIR, PROCESSED_DIR

DB_NAME = "oficio_claro.db"


def db_path(index_dir: Path | None = None) -> Path:
    return (index_dir or INDEX_DIR) / DB_NAME


def connect(path: Path | None = None) -> sqlite3.Connection:
    target = path or db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # timeout=60s evita "database is locked" sob API + reindex na Fly
    conn = sqlite3.connect(target, timeout=60.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 60000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Cria tabelas se não existirem. Nunca dá DROP (apagaria o índice em produção)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS documents (
            document_id TEXT PRIMARY KEY,
            municipality TEXT NOT NULL,
            publication_date TEXT NOT NULL,
            publication_type TEXT NOT NULL DEFAULT 'DO',
            edition INTEGER,
            edition_label TEXT,
            source_url TEXT NOT NULL,
            sha256 TEXT,
            page_count INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL REFERENCES documents(document_id),
            municipality TEXT NOT NULL,
            publication_type TEXT NOT NULL DEFAULT 'DO',
            edition INTEGER,
            edition_label TEXT,
            publication_date TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            text TEXT NOT NULL,
            source_url TEXT NOT NULL,
            extraction_method TEXT NOT NULL,
            act_type TEXT,
            act_number TEXT,
            department TEXT,
            metadata_confidence TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_chunks_doc_page ON chunks(document_id, page_number);

        CREATE TABLE IF NOT EXISTS identifiers (
            identifier_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL REFERENCES documents(document_id),
            page_number INTEGER NOT NULL,
            kind TEXT NOT NULL,
            value_raw TEXT NOT NULL,
            value_norm TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_identifiers_norm ON identifiers(value_norm);
        CREATE INDEX IF NOT EXISTS idx_identifiers_doc_page ON identifiers(document_id, page_number);

        CREATE TABLE IF NOT EXISTS name_mentions (
            token TEXT NOT NULL,
            document_id TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            PRIMARY KEY (token, document_id, page_number)
        );
        CREATE INDEX IF NOT EXISTS idx_name_mentions_token ON name_mentions(token);
        """
    )
    # FTS5: CREATE VIRTUAL TABLE IF NOT EXISTS é suportado no SQLite recente.
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunks_fts'"
    ).fetchone()
    if row is None:
        conn.execute(
            """
            CREATE VIRTUAL TABLE chunks_fts USING fts5(
                chunk_id UNINDEXED,
                document_id UNINDEXED,
                text,
                act_type,
                act_number,
                content='chunks',
                content_rowid='rowid',
                tokenize='unicode61 remove_diacritics 2'
            )
            """
        )
    conn.commit()


def clear_index(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DELETE FROM chunks_fts;
        DELETE FROM name_mentions;
        DELETE FROM identifiers;
        DELETE FROM chunks;
        DELETE FROM documents;
        """
    )
    conn.commit()


def upsert_document(conn: sqlite3.Connection, document: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO documents (
            document_id, municipality, publication_date, publication_type,
            edition, edition_label, source_url, sha256, page_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document["document_id"],
            document["municipality"],
            document["publication_date"],
            document.get("publication_type", "DO"),
            document.get("edition"),
            document.get("edition_label"),
            document["source_url"],
            document.get("sha256"),
            document["page_count"],
        ),
    )


def insert_identifiers(
    conn: sqlite3.Connection, rows: Iterable[dict[str, Any]]
) -> int:
    count = 0
    for row in rows:
        conn.execute(
            """
            INSERT OR REPLACE INTO identifiers (
                identifier_id, document_id, page_number, kind, value_raw, value_norm
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                row["identifier_id"],
                row["document_id"],
                row["page_number"],
                row["kind"],
                row["value_raw"],
                row["value_norm"],
            ),
        )
        count += 1
    return count


def ensure_identifiers_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS identifiers (
            identifier_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            kind TEXT NOT NULL,
            value_raw TEXT NOT NULL,
            value_norm TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_identifiers_norm ON identifiers(value_norm);
        CREATE INDEX IF NOT EXISTS idx_identifiers_doc_page
            ON identifiers(document_id, page_number);
        """
    )


def refresh_identifiers_index(
    *,
    extracted_dir: Path | None = None,
    index_dir: Path | None = None,
) -> dict[str, Any]:
    """Reconstrói só a tabela identifiers (leve; não rechunka o corpus)."""
    from backend.paths import EXTRACTED_DIR

    extracted = extracted_dir or EXTRACTED_DIR
    path = db_path(index_dir)
    conn = connect(path)
    try:
        ensure_identifiers_schema(conn)
        conn.execute("DELETE FROM identifiers")
        total = rebuild_identifiers_from_extracted(conn, extracted)
        conn.commit()
        return {
            "status": "ok",
            "db_path": str(path),
            "identifiers": total,
            "extracted_files": len(list(extracted.glob("*.json"))),
        }
    finally:
        conn.close()


def rebuild_identifiers_from_extracted(
    conn: sqlite3.Connection, extracted_dir: Path
) -> int:
    from backend.processing.identifiers import identifiers_for_document

    total = 0
    for path in sorted(extracted_dir.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        batch = list(identifiers_for_document(document))
        total += insert_identifiers(conn, batch)
    return total


def insert_chunks(conn: sqlite3.Connection, chunks: Iterable[dict[str, Any]]) -> int:
    count = 0
    for chunk in chunks:
        conn.execute(
            """
            INSERT OR REPLACE INTO chunks (
                chunk_id, document_id, municipality, publication_type, edition,
                edition_label, publication_date, page_number, text, source_url,
                extraction_method, act_type, act_number, department, metadata_confidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk["chunk_id"],
                chunk["document_id"],
                chunk["municipality"],
                chunk.get("publication_type", "DO"),
                chunk.get("edition"),
                chunk.get("edition_label"),
                chunk["publication_date"],
                chunk["page_number"],
                chunk["text"],
                chunk["source_url"],
                chunk["extraction_method"],
                chunk.get("act_type"),
                chunk.get("act_number"),
                chunk.get("department"),
                chunk.get("metadata_confidence"),
            ),
        )
        conn.execute(
            """
            INSERT INTO chunks_fts (
                rowid, chunk_id, document_id, text, act_type, act_number
            )
            SELECT rowid, chunk_id, document_id, text, act_type, act_number
            FROM chunks WHERE chunk_id = ?
            """,
            (chunk["chunk_id"],),
        )
        count += 1
    return count


def build_index(
    *,
    processed_dir: Path | None = None,
    index_dir: Path | None = None,
    extracted_dir: Path | None = None,
) -> dict[str, Any]:
    from backend.paths import EXTRACTED_DIR

    processed = processed_dir or PROCESSED_DIR
    extracted = extracted_dir or EXTRACTED_DIR
    chunks_path = processed / "chunks.json"
    if not chunks_path.exists():
        raise FileNotFoundError(
            f"Arquivo de chunks não encontrado: {chunks_path}. Execute o pipeline antes."
        )

    payload = json.loads(chunks_path.read_text(encoding="utf-8"))
    path = db_path(index_dir)
    conn = connect(path)
    try:
        init_schema(conn)

        for summary in payload.get("documents", []):
            doc_path = extracted / f"{summary['document_id']}.json"
            if doc_path.exists():
                document = json.loads(doc_path.read_text(encoding="utf-8"))
                upsert_document(conn, document)
            else:
                upsert_document(
                    conn,
                    {
                        "document_id": summary["document_id"],
                        "municipality": "Bauru",
                        "publication_date": summary.get("publication_date", "1970-01-01"),
                        "publication_type": "DO",
                        "edition": summary.get("edition"),
                        "edition_label": summary.get("edition_label"),
                        "source_url": "",
                        "sha256": None,
                        "page_count": summary["page_count"],
                    },
                )

        inserted = insert_chunks(conn, payload.get("chunks", []))
        id_rows = rebuild_identifiers_from_extracted(conn, extracted)
        conn.commit()
        return {
            "status": "ok",
            "db_path": str(path),
            "documents": len(payload.get("documents", [])),
            "chunks": inserted,
            "identifiers": id_rows,
        }
    finally:
        conn.close()


def main() -> None:
    print(json.dumps(build_index(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()