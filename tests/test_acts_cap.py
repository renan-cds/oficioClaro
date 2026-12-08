"""Várias citações não podem ser cortadas pelo teto antigo de 5 acts."""

from __future__ import annotations

from backend.generation.deterministic import build_deterministic_response


def test_deterministic_returns_more_than_five_name_hits():
    evidences = []
    for i, doc in enumerate(
        [
            "dom_20260228_4099",
            "dom_20251002_4042",
            "dom_20231111_3768",
            "dom_20231021_3760",
            "dom_20231019_3759",
            "dom_20231007_3755",
        ]
    ):
        evidences.append(
            {
                "document_id": doc,
                "page_number": i + 1,
                "text": f"Publicação referente a RENAN COSTA DOS SANTOS no item {i}",
                "source_url": f"https://example/{doc}.pdf",
                "score": 100.0 - i * 5,
                "extraction_method": "local",
                "municipality": "Bauru",
            }
        )
    # Score baixo no primeiro (simula FTS) — ainda precisa aparecer.
    evidences[0]["score"] = 36.0
    evidences[0]["text"] = (
        "Nomeação em virtude do(a) EXONERAÇÃO de RENAN COSTA DOS SANTOS, cargo efetivo"
    )

    resp = build_deterministic_response(
        "exoneração renan costa dos santos", evidences
    )
    acts = resp.get("acts") or []
    ids = {a.get("document_id") for a in acts}
    assert len(acts) >= 6
    assert "dom_20260228_4099" in ids
    # Ato com exoneração perto do nome deve vir antes de listagens.
    assert acts[0]["document_id"] == "dom_20260228_4099"
