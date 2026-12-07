"""Reindex leve da tabela identifiers."""

from pathlib import Path

from backend.indexing.database import connect, init_schema, refresh_identifiers_index, upsert_document
from backend.processing.identifiers import identifiers_for_page


def test_refresh_identifiers_without_full_reindex(tmp_path):
    extracted = tmp_path / "extracted"
    index_dir = tmp_path / "index"
    extracted.mkdir()
    index_dir.mkdir()
    doc = {
        "document_id": "dom_test",
        "municipality": "Bauru",
        "publication_date": "2020-01-01",
        "pages": [{"page_number": 1, "text": "Protocolo 37135"}],
    }
    (extracted / "dom_test.json").write_text(__import__("json").dumps(doc), encoding="utf-8")
    db = index_dir / "oficio_claro.db"
    conn = connect(db)
    init_schema(conn)
    upsert_document(
        conn,
        {
            "document_id": "dom_test",
            "municipality": "Bauru",
            "publication_date": "2020-01-01",
            "publication_type": "DO",
            "edition": None,
            "edition_label": None,
            "source_url": "https://example.invalid/dom.pdf",
            "sha256": None,
            "page_count": 1,
        },
    )
    conn.commit()
    conn.close()

    out = refresh_identifiers_index(extracted_dir=extracted, index_dir=index_dir)
    assert out["identifiers"] >= 1

    conn = connect(db)
    n = conn.execute(
        "SELECT COUNT(*) FROM identifiers WHERE value_norm = ?", ("37135",)
    ).fetchone()[0]
    conn.close()
    assert n == 1