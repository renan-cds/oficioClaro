"""I3 name_mentions + B6 cache + B4 FTS stems."""

from __future__ import annotations

import sqlite3

from backend.indexing.name_index import (
    lookup_docs_for_tokens,
    replace_name_mentions_for_document,
)
from backend.retrieval.lexical_search import _fts_query
from backend.retrieval.query_cache import cache_get, cache_set, search_cache_key


def test_name_mentions_lookup(tmp_path):
    db = sqlite3.connect(tmp_path / "t.db")
    db.row_factory = sqlite3.Row
    pages = [
        {
            "page_number": 3,
            "text": "EXONERAÇÃO de RENAN COSTA DOS SANTOS, cargo efetivo",
        }
    ]
    n = replace_name_mentions_for_document(db, "dom_20260228_4099", pages)
    assert n >= 3
    docs = lookup_docs_for_tokens(db, ["renan", "costa", "santos"], limit=10)
    assert "dom_20260228_4099" in docs
    db.close()


def test_fts_query_includes_legal_prefix():
    q = _fts_query("exoneração renan costa dos santos")
    assert "exoner*" in q or "NEAR(" in q
    assert "NEAR(" in q


def test_query_cache_roundtrip(monkeypatch):
    monkeypatch.setenv("OFICIO_QUERY_CACHE", "1")
    key = search_cache_key("renan", limit=8, fast=True, municipality="Bauru", edition=None, year=None)
    cache_set(key, {"status": "found", "ok": True})
    assert cache_get(key)["ok"] is True


def test_lookup_docs_falls_back_to_chunks_fts_when_name_mentions_empty(tmp_path):
    from backend.indexing.database import connect, init_schema, insert_chunks, upsert_document

    db = connect(tmp_path / "compact.db")
    init_schema(db)
    upsert_document(
        db,
        {
            "document_id": "dom_20240501_3900",
            "municipality": "Bauru",
            "publication_date": "2024-05-01",
            "publication_type": "DO",
            "edition": 3900,
            "edition_label": None,
            "source_url": "https://example/do.pdf",
            "sha256": "abc",
            "page_count": 1,
        },
    )
    insert_chunks(
        db,
        [
            {
                "chunk_id": "c1",
                "document_id": "dom_20240501_3900",
                "municipality": "Bauru",
                "publication_type": "DO",
                "edition": 3900,
                "edition_label": None,
                "publication_date": "2024-05-01",
                "page_number": 1,
                "text": "Fica nomeado RENAN COSTA DOS SANTOS para o cargo efetivo.",
                "source_url": "https://example/do.pdf",
                "extraction_method": "pymupdf",
                "act_type": "Portaria",
                "act_number": "10/2024",
                "department": None,
                "metadata_confidence": "high",
            }
        ],
    )
    db.commit()
    assert db.execute("SELECT COUNT(*) FROM name_mentions").fetchone()[0] == 0
    docs = lookup_docs_for_tokens(db, ["renan", "costa", "santos"], limit=10)
    assert "dom_20240501_3900" in docs
    db.close()
