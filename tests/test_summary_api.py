"""Resumo contextual com páginas N-1, N e N+1."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.generation.page_summary import (
    build_deterministic_why_summary,
    build_excerpt_payload,
    extract_roster_rows,
)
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


def test_deterministic_why_roster_does_not_dump_names():
    roster = (
        "LEI n.º 5975/2010 "
        "BOSA THOMAZ 0050300188 RAFAEL HENRIQUE KUCHAUSKY 0050300167 "
        "RENAN COSTA DOS SANTOS 0050300159 MARIA APARECIDA SILVA 0050300201 "
        "JOAO PEDRO ALMEIDA 0050300111"
    )
    pages = {
        13: "EDITAL de convocação dos servidores.",
        14: roster,
        15: "LEI n.º 5975/2010 disposições finais.",
    }
    text = build_deterministic_why_summary(
        "renan costa dos santos", hit_page=14, pages=pages
    )
    assert "página 14" in text.lower()
    assert "0050300159" in text
    assert "quadro" in text.lower() or "lista" in text.lower()
    # Não deve despejar a lista inteira no resumo.
    assert "BOSA THOMAZ" not in text
    assert "KUCHAUSKY" not in text
    assert text.count("0050300") <= 1


def test_excerpt_payload_as_table():
    page = (
        "BOSA THOMAZ 0050300188 RAFAEL HENRIQUE KUCHAUSKY 0050300167 "
        "RENAN COSTA DOS SANTOS 0050300159 MARIA APARECIDA SILVA 0050300201 "
        "JOAO PEDRO ALMEIDA 0050300111 CARLOS EDUARDO LIMA 0050300199"
    )
    assert len(extract_roster_rows(page)) >= 5
    payload = build_excerpt_payload(page, "renan costa dos santos")
    assert payload["excerpt_kind"] == "table"
    assert payload["excerpt_rows"]
    assert any("RENAN COSTA DOS SANTOS" in row[0] for row in payload["excerpt_rows"])
    assert payload["excerpt_focus"][1] == "0050300159"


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
    assert body["excerpt_kind"] in {"text", "table"}
