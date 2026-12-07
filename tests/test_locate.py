"""Localizador com tabela identifiers."""

from __future__ import annotations

from pathlib import Path

from backend.indexing.database import (
    connect,
    init_schema,
    insert_chunks,
    insert_identifiers,
    upsert_document,
)
from backend.processing.identifiers import identifiers_for_page
from backend.retrieval.locate import build_locate_response, locate_hits


def _seed_db(tmp_path: Path) -> Path:
    db = tmp_path / "test.db"
    conn = connect(db)
    init_schema(conn)
    doc = {
        "document_id": "dom_2020_3000",
        "municipality": "Bauru",
        "publication_date": "2020-06-01",
        "publication_type": "DO",
        "edition": 3000,
        "edition_label": None,
        "source_url": "https://example.invalid/dom.pdf",
        "sha256": None,
        "page_count": 2,
    }
    upsert_document(conn, doc)
    chunk = {
        "chunk_id": "c1",
        "document_id": "dom_2020_3000",
        "municipality": "Bauru",
        "publication_type": "DO",
        "edition": 3000,
        "edition_label": None,
        "publication_date": "2020-06-01",
        "page_number": 5,
        "text": "Protocolo administrativo 37135 registrado nesta publicação.",
        "source_url": doc["source_url"],
        "extraction_method": "text",
        "act_type": None,
        "act_number": None,
        "department": None,
        "metadata_confidence": "low",
    }
    insert_chunks(conn, [chunk])
    insert_identifiers(
        conn,
        identifiers_for_page(
            "dom_2020_3000",
            5,
            chunk["text"],
        ),
    )
    conn.commit()
    conn.close()
    return db


def test_locate_by_protocol(tmp_path):
    db = _seed_db(tmp_path)
    conn = connect(db)
    hits = locate_hits("37135", conn=conn)
    assert len(hits) == 1
    assert hits[0]["page_number"] == 5
    conn.close()


def test_locate_response_mode(tmp_path, monkeypatch):
    db = _seed_db(tmp_path)
    import backend.indexing.database as db_mod
    import backend.indexing.scope as scope_mod
    import backend.retrieval.locate as locate_mod

    fake = lambda index_dir=None: db  # noqa: E731
    monkeypatch.setattr(db_mod, "db_path", fake)
    monkeypatch.setattr(scope_mod, "db_path", fake)
    monkeypatch.setattr(locate_mod, "db_path", fake)
    monkeypatch.setenv("OFICIO_PMB_SEARCH", "0")
    resp = build_locate_response("37135")
    assert resp["mode"] == "locator"
    assert resp["status"] in ("found", "ambiguous")
    assert len(resp["acts"]) >= 1