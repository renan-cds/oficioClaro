"""Trechos dos cards devem conter as palavras da busca, não o cabeçalho do DO."""

from __future__ import annotations

from backend.generation.deterministic import build_deterministic_response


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
