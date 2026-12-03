"""Testes de extração e chunking."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.processing.act_detector import detect_acts
from backend.processing.chunker import chunk_page
from backend.processing.normalizer import normalize_text
from backend.paths import EXTRACTED_DIR


def test_normalize_preserves_accents_and_numbers() -> None:
    text = "Decreto Municipal nº 17.052/2023 — Saúde"
    assert "17.052/2023" in normalize_text(text)
    assert "Saúde" in normalize_text(text)


def test_normalize_hyphen_line_break() -> None:
    assert normalize_text("negocia-\nção") == "negociação"


def test_detect_decreto_and_portaria() -> None:
    text = (
        "Decreto Municipal nº 17.052/2023 Nomeia membros...\n"
        "Portaria GS nº 87/2024 Constitui a Sala..."
    )
    acts = detect_acts(text)
    types = {item["act_type"] for item in acts}
    assert "Decreto Municipal" in types
    assert "Portaria GS" in types


def test_chunk_page_does_not_cross_pages() -> None:
    document = {
        "document_id": "dom_20230914_3745",
        "municipality": "Bauru",
        "publication_date": "2023-09-14",
        "edition": 3745,
        "source_url": "https://example.invalid/do.pdf",
    }
    page = {
        "page_number": 2,
        "text": ("Parágrafo um sobre o Conselho Municipal de Saúde. " * 40)
        + "\n\n"
        + ("Parágrafo dois sobre posse e exercício. " * 40),
        "extraction_method": "pymupdf",
    }
    chunks = chunk_page(document=document, page=page)
    assert chunks
    assert all(chunk["page_number"] == 2 for chunk in chunks)
    assert all(chunk["document_id"] == "dom_20230914_3745" for chunk in chunks)
    assert all(chunk["chunk_id"].startswith("dom_3745_p2_c") for chunk in chunks)


@pytest.mark.skipif(
    not any(EXTRACTED_DIR.glob("dom_*.json")),
    reason="Execute scripts/run_pipeline.py antes para gerar extrações.",
)
def test_golden_pages_exist_in_extracted_documents() -> None:
    expectations = {
        "dom_20230914_3745": (2, 73),
        "dom_20240203_3800": (14, 55),
        "dom_20170314_2803": (1, 20),
    }
    for document_id, (page_number, page_count) in expectations.items():
        path = EXTRACTED_DIR / f"{document_id}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["page_count"] == page_count
        pages = {page["page_number"] for page in document["pages"]}
        assert page_number in pages
        page = next(p for p in document["pages"] if p["page_number"] == page_number)
        assert page["text"].strip(), f"Página {page_number} de {document_id} sem texto"
