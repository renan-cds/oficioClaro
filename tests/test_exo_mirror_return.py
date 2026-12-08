"""Com ato+nome, o espelho deve bastar — sem enrich que estoura timeout."""

from __future__ import annotations

from backend.retrieval.match_policy import pick_portal_anchors
from backend.retrieval.retrieve import _merge_evidences_by_doc, _unique_doc_count


def test_anchors_never_start_with_santos():
    anchors = pick_portal_anchors("exoneração renan costa dos santos")
    assert anchors
    assert anchors[0] == "renan"
    assert "santos" not in anchors[0]


def test_single_exo_hit_is_enough_to_return():
    """1 DO com o ato já é sucesso; não exige 5 docs únicos."""
    merged = _merge_evidences_by_doc(
        [
            {
                "document_id": "dom_20260228_4099",
                "text": (
                    "Nomeação em virtude do(a) EXONERAÇÃO de "
                    "RENAN COSTA DOS SANTOS, cargo efetivo"
                ),
                "score": 90.0,
            }
        ],
        [],
        limit=10,
    )
    assert _unique_doc_count(merged) == 1
    assert merged[0]["document_id"] == "dom_20260228_4099"
