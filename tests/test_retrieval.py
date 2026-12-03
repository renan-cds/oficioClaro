"""Testes de recuperação lexical e casos de falha."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.generation.deterministic import build_deterministic_response
from backend.paths import INDEX_DIR, TESTS_DIR
from backend.retrieval.lexical_search import search_lexical

DB = INDEX_DIR / "oficio_claro.db"
GOLDEN = json.loads((TESTS_DIR / "golden_cases.json").read_text(encoding="utf-8"))
FAILURES = json.loads((TESTS_DIR / "failure_cases.json").read_text(encoding="utf-8"))

pytestmark = pytest.mark.skipif(
    not DB.exists(),
    reason="Índice ausente. Execute: python scripts/run_pipeline.py",
)


@pytest.mark.parametrize("case", GOLDEN, ids=[case["id"] for case in GOLDEN])
@pytest.mark.parametrize("run", [1, 2], ids=["run1", "run2"])
def test_golden_case_retrieval(case: dict, run: int) -> None:
    results = search_lexical(case["query"], limit=10)
    assert results, f"Nenhum resultado para o caso {case['id']}"

    expected = case["expected"]
    top_docs = {item["document_id"] for item in results[:5]}
    assert expected["document_id"] in top_docs

    matching = [
        item
        for item in results
        if item["document_id"] == expected["document_id"]
        and item["page_number"] == expected["page_number"]
    ]
    assert matching, (
        f"Caso {case['id']}: edição/página esperada não recuperada "
        f"(edição {expected['edition']}, página {expected['page_number']})"
    )

    blob = " ".join(item["text"] for item in matching)
    for term in case["must_match_terms"]:
        assert term.lower() in blob.lower() or any(
            term.lower() in (item.get("act_number") or "").lower() for item in matching
        )


@pytest.mark.parametrize("case", FAILURES, ids=[case["id"] for case in FAILURES])
def test_failure_cases_do_not_fabricate(case: dict) -> None:
    evidences = search_lexical(case["query"], limit=5)
    response = build_deterministic_response(case["query"], evidences)
    assert response["status"] in case["expected_status"]

    if case.get("must_not_fabricate_act"):
        for act in response.get("acts", []):
            # Números claramente inventados nos cenários F1 não podem aparecer.
            assert "99999" not in (act.get("act_number") or "")
            assert "2099" not in (act.get("act_number") or "")

    if case.get("must_mention_bauru_scope"):
        text = (response.get("answer") or "") + " " + (response.get("scope_note") or "")
        assert "Bauru" in text

    if case.get("must_state_out_of_scope"):
        assert response["status"] == "not_found"
        assert response.get("refusal_reason") == "out_of_scope_internal"
