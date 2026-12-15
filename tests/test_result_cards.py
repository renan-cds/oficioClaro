from backend.generation.result_cards import (
    act_to_result_card,
    format_date_br,
    sort_acts_newest_first,
)


def test_act_to_result_card_shapes_mobile_fields() -> None:
    card = act_to_result_card(
        {
            "act_type": "Decreto Municipal",
            "act_number": "17.052/2023",
            "publication_date": "2023-09-14",
            "page_number": 2,
            "page_count": 73,
            "edition": 3745,
            "excerpt": "Nomeia os membros do CMS.",
            "source_url": "https://example.test/do.pdf#page=2",
            "document_id": "dom_20230914_3745",
        }
    )
    assert card["title"] == "Decreto Municipal nº 17.052/2023"
    assert card["source_badge"] == "Índice"
    assert card["category"] == "Decreto Municipal"
    assert card["publication_date_display"] == "14/09/2023"
    assert card["page_label"] == "p. 2–4"
    assert card["snippet"]


def test_format_date_br() -> None:
    assert format_date_br("2026-12-15") == "15/12/2026"
    assert format_date_br("2026-01-05") == "05/01/2026"
    assert format_date_br("15/12/2026") == "15/12/2026"
    assert format_date_br(None) is None


def test_sort_acts_newest_first() -> None:
    acts = [
        {"document_id": "dom_20200130_3219", "publication_date": "2020-01-30", "edition": 3219, "page_number": 46},
        {"document_id": "dom_20261024_4194", "publication_date": "2026-10-24", "edition": 4194, "page_number": 10},
        {"document_id": "dom_no_date", "publication_date": None, "edition": None, "page_number": 1},
        {"document_id": "dom_20260115_especial_01", "publication_date": "2026-01-15", "edition": None, "page_number": 47},
        {"document_id": "dom_20260115_especial_01", "publication_date": "2026-01-15", "edition": None, "page_number": 40},
        {"document_id": "dom_20251213_4071", "publication_date": "2025-12-13", "edition": 4071, "page_number": 41},
    ]
    ordered = sort_acts_newest_first(acts)
    dates = [a["publication_date"] for a in ordered]
    assert dates == [
        "2026-10-24",
        "2026-01-15",
        "2026-01-15",
        "2025-12-13",
        "2020-01-30",
        None,
    ]
    # Mesma data: página menor vem antes.
    assert [ordered[1]["page_number"], ordered[2]["page_number"]] == [40, 47]


def test_malformed_act_number_ignored_and_republished_deduped() -> None:
    from backend.generation.result_cards import dedupe_republished_acts

    card = act_to_result_card(
        {
            "act_type": "Decreto Municipal",
            "act_number": "./2024",
            "publication_date": "2024-03-23",
            "page_number": 47,
            "excerpt": "Dispõe sobre guarda permanente.",
            "document_id": "dom_20240323_3820",
        }
    )
    assert card["title"] == "Decreto Municipal"

    dup_excerpt = (
        "Ementa: Requisitos; Regra permanente; Regras transitórias "
        "(Emendas Constitucionais nº 20/1998, 41/2003, 47/2005 e 70/2012)."
    )
    acts = sort_acts_newest_first(
        [
            {"document_id": "dom_20230425_3688", "publication_date": "2023-04-25", "edition": 3688, "page_number": 5, "excerpt": dup_excerpt},
            {"document_id": "dom_20230506_3692", "publication_date": "2023-05-06", "edition": 3692, "page_number": 45, "excerpt": dup_excerpt},
            {"document_id": "dom_20241112_3914", "publication_date": "2024-11-12", "edition": 3914, "page_number": 19, "excerpt": "Portaria diferente sobre regras do RPPS."},
        ]
    )
    deduped = dedupe_republished_acts(acts)
    assert [a["publication_date"] for a in deduped] == ["2024-11-12", "2023-05-06"]