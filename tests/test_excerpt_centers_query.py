"""Trechos dos cards devem conter as palavras da busca, não o cabeçalho do DO."""

from __future__ import annotations

from backend.generation.deterministic import build_deterministic_response
from backend.generation.result_cards import act_to_result_card
from backend.retrieval.match_policy import excerpt_from_text


def test_excerpt_centers_on_searched_name():
    header = (
        "21 DIÁRIO OFICIAL DE BAURU TERÇA, 19 DE DEZEMBRO DE 2.017 "
        "Notificamos os contribuintes abaixo relacionados, no prazo de 10 (dez) dias "
        "para regularização de débitos municipais conforme legislação vigente. "
    )
    # Nome bem depois do cabeçalho — o recorte antigo pegava só o início.
    body = (
        "Fica exonerado, a pedido, o servidor RENAN COSTA DOS SANTOS, "
        "matrícula 12345, do cargo de Analista, lotado na Secretaria X."
    )
    padding = " ".join(["texto irrelevante"] * 40)
    evidences = [
        {
            "document_id": "dom_20171219_2906",
            "page_number": 14,
            "text": header + padding + body,
            "source_url": "https://example/do.pdf",
            "score": 80.0,
            "extraction_method": "local",
            "municipality": "Bauru",
            "act_type": "Decreto Municipal",
            "act_number": "11.579/2017",
        }
    ]

    resp = build_deterministic_response("renan costa dos santos", evidences)
    acts = resp.get("acts") or []
    assert acts
    excerpt = (acts[0].get("excerpt") or "").lower()
    assert "renan" in excerpt
    assert "santos" in excerpt
    # Não deve ser só o cabeçalho do diário.
    assert "notificamos os contribuintes" not in excerpt


def test_excerpt_leads_with_full_name_in_dense_list():
    # Lista alfabética: HIAGO/HIASMIM antes de HIGINO — o clamp de 2 linhas
    # escondia o nome se o recorte começasse cedo demais.
    prefix = (
        "HERIVELTON SOUZA DE OLIVEIRA 0039200320 "
        "HIAGO IGNER GONCALVES 0039203173 "
        "HIASMIM FREITAS FELISBINO 0039200341 "
    )
    target = "HIGINO DIEGO CARVALHO DA ROCHA 0039201154 "
    suffix = "HIGOR LEONY DE OLIVEIRA RIBEIRO 0039209999 " + ("nome " * 80)
    text = prefix + target + suffix
    excerpt = excerpt_from_text(text, "Higino Diego", limit=220)
    low = excerpt.lower()
    assert "higino" in low and "diego" in low
    # Nome completo deve aparecer cedo (visível no card).
    assert low.find("higino") < 50
    card = act_to_result_card(
        {
            "act_type": "Publicação",
            "excerpt": excerpt,
            "document_id": "dom_test",
            "page_number": 15,
            "source_url": "https://www2.bauru.sp.gov.br/x.pdf",
            "provenance": "local",
        }
    )
    sn = (card.get("snippet") or "").lower()
    assert "higino diego" in sn or ("higino" in sn and "diego" in sn)
    assert sn.find("higino") < 50
