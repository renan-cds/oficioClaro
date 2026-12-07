"""Testes de interpretação da consulta (edição vs protocolo)."""

from __future__ import annotations

from backend.retrieval.query_parse import (
    is_protocol_number_query,
    parse_query_filters,
)


def test_protocol_37135_not_edition() -> None:
    assert is_protocol_number_query("37135")
    parsed = parse_query_filters("37135", {})
    assert parsed["edition"] is None
    assert parsed["is_protocol_number"] is True


def test_plain_edition_number() -> None:
    parsed = parse_query_filters("3745", {})
    assert parsed["edition"] == 3745
    assert parsed["is_protocol_number"] is False


def test_edition_phrase() -> None:
    parsed = parse_query_filters("portaria na edição 3932", {})
    assert parsed["edition"] == 3932


def test_api_edition_overrides_inference() -> None:
    parsed = parse_query_filters("37135", {"edition": 3476})
    assert parsed["edition"] == 3476