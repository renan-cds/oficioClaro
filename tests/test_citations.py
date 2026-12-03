"""Testes do contrato de citação e validação de evidências."""

from __future__ import annotations

import pytest

from backend.generation.deterministic import build_deterministic_response
from backend.generation.response_validator import ValidationError, validate_act, validate_response
from backend.indexing.database import connect, db_path
from backend.paths import INDEX_DIR
from backend.retrieval.lexical_search import search_lexical

pytestmark = pytest.mark.skipif(
    not (INDEX_DIR / "oficio_claro.db").exists(),
    reason="Índice ausente. Execute: python scripts/run_pipeline.py",
)


def test_pdf_link_includes_page_fragment() -> None:
    results = search_lexical(
        "Sala de Situação das Arboviroses Portaria GS",
        limit=5,
    )
    assert results
    for item in results:
        assert item["pdf_url"].endswith(f"#page={item['page_number']}")
        assert item["source_url"] in item["pdf_url"]


def test_validate_act_accepts_real_chunk() -> None:
    results = search_lexical("Conselho Municipal de Saúde decreto", limit=3)
    assert results
    item = results[0]
    act = {
        "act_type": item.get("act_type"),
        "act_number": item.get("act_number"),
        "edition": item["edition"],
        "page_number": item["page_number"],
        "excerpt": item["text"][:200],
        "document_id": item["document_id"],
        "source_url": item["pdf_url"],
        "chunk_ids": [item["chunk_id"]],
    }
    validated = validate_act(act)
    assert validated["source_url"].endswith(f"#page={item['page_number']}")


def test_validate_act_rejects_invented_document() -> None:
    with pytest.raises(ValidationError):
        validate_act(
            {
                "act_type": "Decreto Municipal",
                "act_number": "00.000/2099",
                "edition": 1,
                "page_number": 1,
                "excerpt": "texto inventado",
                "document_id": "dom_20990101_1",
                "source_url": "https://example.invalid/x.pdf#page=1",
                "chunk_ids": ["dom_1_p1_c01"],
            }
        )


def test_end_to_end_deterministic_response_has_citation_fields() -> None:
    query = (
        "Preciso do decreto de nomeação dos membros do Conselho Municipal de Saúde "
        "publicado no Diário Oficial."
    )
    evidences = search_lexical(query, limit=8)
    raw = build_deterministic_response(query, evidences)
    validated = validate_response(raw)
    assert validated["status"] in {"found", "ambiguous"}
    assert validated["acts"]
    act = validated["acts"][0]
    for field in ("edition", "page_number", "excerpt", "document_id", "source_url", "chunk_ids"):
        assert act.get(field)
    assert "#page=" in act["source_url"]
