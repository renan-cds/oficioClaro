from backend.generation.result_cards import act_to_result_card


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
    assert card["source_badge"] == "Espelho"
    assert card["category"] == "Decreto Municipal"
    assert card["page_label"] == "p. 2–4"
    assert card["snippet"]