from backend.retrieval.match_policy import pick_portal_anchors
from backend.retrieval.retrieve import _local_strict_hits


def test_anchors_for_renan_query():
    anchors = pick_portal_anchors("exoneração renan costa dos santos")
    assert "renan" in anchors[0]


def test_local_strict_filters_homonym_pages():
    q = "exoneração renan costa dos santos"
    evidences = [
        {"text": "Id. RENAN ERIC DA SILVA; VICTOR DA COSTA; WANDERSON DOS SANTOS"},
        {
            "text": (
                "em virtude da exoneração de Renan Costa dos Santos, "
                "cargo efetivo de agente"
            )
        },
    ]
    ok = _local_strict_hits(q, evidences)
    assert len(ok) == 1
    assert "Renan Costa dos Santos" in ok[0]["text"]
