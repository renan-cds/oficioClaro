from backend.processing.act_kind import classify_act_kind
from backend.processing.act_detector import enrich_chunk_metadata


def test_classify_exoneracao() -> None:
    assert classify_act_kind("Exonera RENAN do cargo") == "exoneracao"


def test_enrich_adds_kind_to_index_text() -> None:
    chunk = enrich_chunk_metadata(
        {
            "chunk_id": "c1",
            "document_id": "dom_x",
            "municipality": "Bauru",
            "publication_date": "2026-01-01",
            "page_number": 1,
            "text": "Exoneração de fulano de tal",
            "source_url": "http://x",
            "extraction_method": "pymupdf",
        }
    )
    assert "exoneracao" in chunk["text"].lower()
    assert chunk.get("department") == "exoneracao"