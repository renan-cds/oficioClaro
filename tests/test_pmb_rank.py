from backend.retrieval.pmb_augment import rank_pmb_hits


def test_rank_pmb_prefers_name_match():
    hits = [
        {"rank": 1, "title": "DO 1", "excerpt": "exoneração genérica de servidor"},
        {
            "rank": 2,
            "title": "DO 2",
            "excerpt": "exoneração da servidora Ana Beatriz Corpassi a pedido",
        },
    ]
    ranked = rank_pmb_hits("exoneração ana beatriz corpassi", hits)
    assert "Ana Beatriz" in ranked[0]["excerpt"]