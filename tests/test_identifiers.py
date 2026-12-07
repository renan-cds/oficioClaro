"""Extração e normalização de identificadores."""

from backend.processing.identifiers import (
    digits_only,
    extract_from_text,
    identifiers_for_page,
    normalize_lookup_term,
)


def test_normalize_protocol_digits():
    assert normalize_lookup_term("37135") == "37135"
    assert normalize_lookup_term("37.135") == "37135"


def test_extract_protocol_and_act():
    text = (
        "Processo nº 37135 e Decreto Municipal 17.052/2023 em tramitação. "
        "Outro processo 37135/2024."
    )
    found = extract_from_text(text)
    protocols = [norm for kind, _raw, norm in found if kind == "protocol"]
    acts = [norm for kind, _raw, norm in found if kind == "act_number"]
    assert "37135" in protocols
    assert any(n.startswith("17052") for n in acts)


def test_identifiers_for_page_unique():
    rows = identifiers_for_page(
        "dom_2023_3745",
        2,
        "Referência ao protocolo 37135 na mesma página 37135.",
    )
    norms = [r["value_norm"] for r in rows if r["kind"] == "protocol"]
    assert norms.count("37135") == 1