"""Interpretação leve da pergunta (edição vs protocolo/processo)."""

from __future__ import annotations

import re
from typing import Any

# Faixa típica do número sequencial do DOM Bauru (2017–2026).
DOM_EDITION_MIN = 2_500
DOM_EDITION_MAX = 9_999

EDITION_IN_QUERY = re.compile(
    r"(?:edi[cç][aã]o|ed\.?)\s*(?:n[ºo°\.]*)?\s*(\d{3,5})",
    re.IGNORECASE,
)
YEAR_IN_QUERY = re.compile(r"\b(19|20)\d{2}\b")
PURE_NUMERIC = re.compile(r"^\d+$")


def is_protocol_number_query(question: str) -> bool:
    """Número longo (processo/protocolo), não confundir com edição do DOM."""
    text = question.strip()
    if not PURE_NUMERIC.fullmatch(text):
        return False
    # Edições atuais têm até 4 dígitos; 5+ costuma ser processo ou cadastro.
    return len(text) >= 5


def is_dom_edition_number(value: int, *, as_plain_digits: bool) -> bool:
    if not (DOM_EDITION_MIN <= value <= DOM_EDITION_MAX):
        return False
    if as_plain_digits and len(str(value)) > 4:
        return False
    return True


def parse_query_filters(question: str, explicit: dict[str, Any]) -> dict[str, Any]:
    """
    Mescla filtros explícitos da API com sinais na pergunta.
    Retorna: query (texto FTS), edition, year, is_protocol_number.
    """
    edition = explicit.get("edition")
    year = explicit.get("year")
    text = question.strip()

    if edition is None:
        match = EDITION_IN_QUERY.search(text)
        if match:
            edition = int(match.group(1))
        elif PURE_NUMERIC.fullmatch(text):
            value = int(text)
            if is_dom_edition_number(value, as_plain_digits=True) and len(text) <= 4:
                edition = value

    if year is None:
        year_match = YEAR_IN_QUERY.search(text)
        if year_match:
            year = year_match.group(0)

    return {
        "query": question,
        "edition": edition,
        "year": year,
        "municipality": explicit.get("municipality"),
        "is_protocol_number": is_protocol_number_query(question),
    }


def effective_search_limit(base_limit: int, *, is_protocol_number: bool) -> int:
    if is_protocol_number:
        return min(48, max(base_limit, 24))
    return base_limit