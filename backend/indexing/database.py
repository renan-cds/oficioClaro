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
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS chunks_fts;
        DROP TABLE IF EXISTS chunks;
        DROP TABLE IF EXISTS documents;

        CREATE TABLE documents (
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

        CREATE TABLE chunks (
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

        CREATE VIRTUAL TABLE chunks_fts USING fts5(
            chunk_id UNINDEXED,
            document_id UNINDEXED,
            text,
            act_type,
            act_number,
            content='chunks',
            content_rowid='rowid',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.commit()


def clear_index(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DELETE FROM chunks_fts;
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
        conn.commit()
        return {
            "status": "ok",
            "db_path": str(path),
            "documents": len(payload.get("documents", [])),
            "chunks": inserted,
        }
    finally:
        conn.close()


def main() -> None:
    print(json.dumps(build_index(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()