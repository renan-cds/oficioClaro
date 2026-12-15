"""Resumo contextual com páginas N-1, N e N+1."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.generation.page_summary import (
    build_deterministic_why_summary,
    build_excerpt_payload,
    extract_roster_rows,
    infer_roster_purpose,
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


def test_deterministic_why_does_not_repeat_long_query_phrase():
    query = "me diga algo sobre uso de cartão e crachá pra bater ponto"
    pages = {
        3: "DECRETO anterior.",
        4: "DECRETO Nº 13.766 estabelece normas de uso do Cartão de Identificação Funcional.",
        5: "Edital de convocação.",
    }
    text = build_deterministic_why_summary(query, hit_page=4, pages=pages)
    assert query not in text
    assert not text.startswith("“")
    assert "página 4" in text.lower()
    assert "13.766" in text


def test_roster_code_name_pairing_inscricao():
    page = (
        "2º ANDAR\nSALA 213\nINSCRIÇÃO\nNOME\n"
        "0050300178\nRENAN COSTA DOS SANTOS\n"
        "0050300159\nRENAN MENEGHETI DE MORAES\n"
        "0050300039\nRENATA HELENA DIAS DE SOUZA\n"
        "0050300017\nRONALD COSTA DA SILVA\n"
        "0050300054\nSAMIRA HOSANA DA SILVA\n"
    )
    rows = extract_roster_rows(page)
    by_name = {n: c for n, c in rows}
    assert by_name["RENAN COSTA DOS SANTOS"] == "0050300178"
    assert by_name["RENAN MENEGHETI DE MORAES"] == "0050300159"
    payload = build_excerpt_payload(page, "renan costa dos santos")
    assert payload["excerpt_kind"] == "table"
    assert payload["excerpt_focus"] == ["RENAN COSTA DOS SANTOS", "0050300178"]
    assert payload["excerpt_headers"][1].lower().startswith("inscri")


def test_deterministic_why_explains_inscricao_purpose():
    pages = {
        12: (
            "EDITAL DE CONVOCAÇÃO PARA PROVA OBJETIVA DO CONCURSO PÚBLICO "
            "PARA O CARGO DE ANALISTA DE DESENVOLVIMENTO DE SISTEMAS - EDITAL 12/2025. "
            "CONVOCA OS CANDIDATOS ABAIXO RELACIONADOS para a realização da PROVA OBJETIVA."
        ),
        13: "Normas da PROVA OBJETIVA. Edital 12/2025.",
        14: (
            "2º ANDAR\nSALA 213\nINSCRIÇÃO\nNOME\n"
            "0050300178\nRENAN COSTA DOS SANTOS\n"
            "0050300159\nRENAN MENEGHETI DE MORAES\n"
            "0050300039\nRENATA HELENA DIAS DE SOUZA\n"
            "0050300017\nRONALD COSTA DA SILVA\n"
            "0050300054\nSAMIRA HOSANA DA SILVA\n"
        ),
        15: "Continuação da lista de candidatos.",
    }
    purpose = infer_roster_purpose(pages[12], pages[13], pages[14])
    assert purpose
    assert "prova objetiva" in purpose.lower()
    assert "desenvolvimento de sistemas" in purpose.lower() or "12/2025" in purpose

    text = build_deterministic_why_summary(
        "renan costa dos santos", hit_page=14, pages=pages
    )
    assert "página 14" in text.lower()
    assert "0050300178" in text
    assert "inscri" in text.lower()
    assert "prova objetiva" in text.lower()
    assert "não é matrícula funcional" in text.lower()
    assert "BOSA THOMAZ" not in text


def test_deterministic_why_roster_does_not_dump_names():
    roster = (
        "INSCRIÇÃO\nNOME\n"
        "0050300188\nBOSA THOMAZ\n"
        "0050300167\nRAFAEL HENRIQUE KUCHAUSKY\n"
        "0050300159\nRENAN COSTA DOS SANTOS\n"
        "0050300201\nMARIA APARECIDA SILVA\n"
        "0050300111\nJOAO PEDRO ALMEIDA\n"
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
    assert "quadro" in text.lower() or "lista" in text.lower() or "inscri" in text.lower()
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
