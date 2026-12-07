from pathlib import Path

from backend.paths import EXTRACTED_DIR
from backend.retrieval.match_policy import text_matches_policy
from backend.retrieval.pmb_enrich import (
    document_id_from_pdf_url,
    enrich_hit_from_local,
    enrich_pmb_hits,
)


def test_document_id_from_url():
    url = "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2024/05/do_20240510_3900.pdf"
    assert document_id_from_pdf_url(url) == "dom_20240510_3900"


def test_enrich_from_extracted_json(tmp_path, monkeypatch):
    monkeypatch.setenv("OFICIO_PMB_ENRICH", "1")
    doc_id = "dom_20240510_3900"
    extracted = EXTRACTED_DIR / f"{doc_id}.json"
    # usar diretório temporário
    monkeypatch.setattr(
        "backend.retrieval.pmb_enrich.EXTRACTED_DIR",
        tmp_path,
    )
    monkeypatch.setattr(
        "backend.retrieval.pmb_enrich.RAW_DIR",
        tmp_path,
    )
    payload = {
        "document_id": doc_id,
        "pages": [
            {
                "page_number": 3,
                "text": "Exoneração a pedido da servidora Ana Beatriz Corpassi do cargo.",
            },
            {"page_number": 1, "text": "Sumário do diário oficial"},
        ],
    }
    (tmp_path / f"{doc_id}.json").write_text(
        __import__("json").dumps(payload), encoding="utf-8"
    )
    hit = {
        "rank": 1,
        "title": "DO 3.900",
        "excerpt": "exoneração genérica",
        "source_url": (
            "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/"
            "2024/05/do_20240510_3900.pdf"
        ),
    }
    enriched = enrich_hit_from_local("exoneração ana beatriz corpassi", hit)
    assert enriched is not None
    assert enriched["page_number"] == 3
    assert "corpassi" in enriched["excerpt"].lower()
    assert enriched["enriched"] is True

    ranked = enrich_pmb_hits("exoneração ana beatriz corpassi", [hit])
    assert len(ranked) == 1


def test_policy_still_rejects_frenhe():
    assert not text_matches_policy(
        "exoneração ana beatriz corpassi",
        "em substituição a Ana Beatriz Frenhe",
    )


def test_enrich_prefers_legal_act_over_name_list(tmp_path, monkeypatch):
    monkeypatch.setenv("OFICIO_PMB_ENRICH", "1")
    monkeypatch.setattr("backend.retrieval.pmb_enrich.EXTRACTED_DIR", tmp_path)
    monkeypatch.setattr("backend.retrieval.pmb_enrich.RAW_DIR", tmp_path)

    list_id = "dom_20260919_4180"
    act_id = "dom_20260709_4151"
    (tmp_path / f"{list_id}.json").write_text(
        __import__("json").dumps(
            {
                "document_id": list_id,
                "pages": [
                    {
                        "page_number": 5,
                        "text": (
                            "ANA ANGELICA LOPES BOTELHO 0053300638 "
                            "ANA BEATRIZ CORPASSI 0053300692 ANA C M OLIVEIRA"
                        ),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / f"{act_id}.json").write_text(
        __import__("json").dumps(
            {
                "document_id": act_id,
                "pages": [
                    {
                        "page_number": 4,
                        "text": (
                            "figura a servidora Ana Beatriz Corpassi, "
                            "matrícula 37015, Agente Comunitário de Saúde, "
                            "em estágio probatório: deixo de exonerar de ofício."
                        ),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    hits = [
        {
            "rank": 1,
            "title": "DO 4.180 - 19/09/2026",
            "excerpt": "listagem funcional",
            "source_url": (
                "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/"
                "2026/09/do_20260919_4180.pdf"
            ),
        },
        {
            "rank": 2,
            "title": "DO 4.151 - 09/07/2026",
            "excerpt": "header do diario",
            "source_url": (
                "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/"
                "2026/07/do_20260709_4151.pdf"
            ),
        },
    ]
    ranked = enrich_pmb_hits(
        "exoneração ana beatriz corpassi", hits, max_scan=5, max_downloads=5
    )
    assert ranked
    assert "4151" in (ranked[0].get("source_url") or "")
    assert ranked[0].get("page_number") == 4
    # listagem pura não deve aparecer quando há ato jurídico
    assert all("4180" not in (h.get("source_url") or "") for h in ranked)
