"""Resumo contextual com páginas N-1, N e N+1."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.generation.page_summary import build_deterministic_why_summary
from backend.retrieval.page_context import load_adjacent_pages


def test_load_adjacent_pages_from_fixture():
    packed = load_adjacent_pages("dom_20230914_3745", 2, radius=1)
    assert packed["source"] in {"extracted", "mixed", "chunks", "pdf"}
    assert 2 in {int(p) for p in packed["pages"]}
    assert "DECRETO" in (packed["pages"].get("2") or "").upper()


def test_deterministic_why_mentions_act_and_neighbors():
    pages = {
        1: "Introdução administrativa do diário.",
        2: "DECRETO MUNICIPAL Nº 17.052/2023 Nomeia membros. Comparece RENAN COSTA.",
        3: "Continuação da posse dos conselheiros.",
    }
    text = build_deterministic_why_summary("renan", hit_page=2, pages=pages)
    assert "página 2" in text.lower()
    assert "renan" in text.lower()
    assert "17.052" in text or "DECRETO" in text.upper()
    assert "página 1" in text.lower() or "página 3" in text.lower()


def test_summary_endpoint_fixture():
    client = TestClient(app)
    res = client.get(
        "/api/summary",
        params={
            "document_id": "dom_20230914_3745",
            "page": 2,
            "query": "conselho municipal de saúde",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["page"] == 2
    assert body["pages_used"]
    assert body["summary"]
    assert body["source"] != "none"
