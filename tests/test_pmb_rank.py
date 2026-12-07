from backend.retrieval.pmb_augment import filter_relevant_pmb_hits, rank_pmb_hits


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
    assert len(ranked) == 1
    assert "corpassi" in ranked[0]["excerpt"].lower()


def test_rejects_wrong_ana_beatriz():
    hits = [
        {
            "rank": 1,
            "title": "DO 4.172",
            "excerpt": (
                "em substituição a Ana Beatriz Frenhe, anteriormente designada "
                "na comissão"
            ),
        },
        {
            "rank": 2,
            "title": "DO 9",
            "excerpt": "exoneração de Ana Beatriz Corpassi do cargo x",
        },
    ]
    filtered = filter_relevant_pmb_hits("exoneração ana beatriz corpassi", hits)
    assert len(filtered) == 1
    assert "corpassi" in filtered[0]["excerpt"].lower()