"""Quando usar o portal PMB além do espelho local."""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Any


def pmb_search_enabled() -> bool:
    return os.getenv("OFICIO_PMB_SEARCH", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


_STOPWORDS = frozenset(
    {
        "dos",
        "das",
        "nos",
        "nas",
        "que",
        "para",
        "com",
        "por",
        "uma",
        "uns",
        "the",
        "de",
        "da",
        "do",
        "em",
        "no",
        "na",
    }
)

# Termos jurídicos frequentes — não bastam sozinhos para validar um hit PMB.
_GENERIC_TERMS = frozenset(
    {
        "exoneracao",
        "nomeacao",
        "designacao",
        "portaria",
        "decreto",
        "lei",
        "servidor",
        "servidora",
        "funcionario",
        "funcionaria",
        "ato",
        "publicacao",
        "diario",
        "oficial",
        "municipal",
        "secretaria",
        "comissao",
        "pedido",
        "contrato",
        "pregao",
        "edital",
    }
)


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"\s+", " ", stripped).strip().lower()


def phrase_covered_by_evidences(question: str, evidences: list[dict[str, Any]]) -> bool:
    """True só se um mesmo trecho local contiver a consulta (evita FTS por palavras soltas)."""
    full = _norm(question)
    parts = full.split()
    if len(parts) < 2:
        return True

    # Nomes e frases longas: exige a sequência completa em um trecho.
    if len(parts) >= 3:
        for item in evidences[:10]:
            text = _norm(item.get("text") or "")
            if text and full in text:
                return True
        return False

    words = [w for w in parts if len(w) > 2 and w not in _STOPWORDS]
    if len(words) < 2:
        return True
    phrase = " ".join(words)
    for item in evidences[:10]:
        text = _norm(item.get("text") or "")
        if not text:
            continue
        if phrase in text:
            return True
        if all(w in text for w in words):
            return True
    return False


def query_tokens(question: str) -> list[str]:
    return [
        w
        for w in _norm(question).split()
        if len(w) > 2 and w not in _STOPWORDS
    ]


def distinctive_tokens(question: str) -> list[str]:
    """Termos que identificam a consulta (nomes, sobrenomes), não o tipo de ato."""
    return [t for t in query_tokens(question) if t not in _GENERIC_TERMS]


def _hit_body_text(hit: dict[str, Any]) -> str:
    return _norm(hit.get("excerpt") or "")


def filter_relevant_pmb_hits(query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Descarta hits do portal em que o trecho não contém os termos distintivos.
    Evita retornar DO só por coincidência de 'Ana' + 'exoneração'.
    """
    if not hits:
        return []
    distinctive = distinctive_tokens(query)
    if len(distinctive) >= 2:
        strict = [h for h in hits if all(t in _hit_body_text(h) for t in distinctive)]
        if strict:
            return strict
        anchor = max(distinctive, key=len)
        if len(anchor) >= 5:
            by_anchor = [h for h in hits if anchor in _hit_body_text(h)]
            if by_anchor:
                return by_anchor
        return []

    tokens = query_tokens(query)
    if len(tokens) >= 2:
        return [
            h
            for h in hits
            if all(t in _hit_body_text(h) for t in tokens)
        ]
    return hits


def rank_pmb_hits(query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ordena hits do portal pela presença dos termos da consulta no trecho."""
    tokens = query_tokens(query)
    distinctive = distinctive_tokens(query)
    if not tokens or not hits:
        return hits

    def score_hit(hit: dict[str, Any]) -> tuple[int, int, int]:
        text = _hit_body_text(hit)
        matched_all = sum(1 for t in tokens if t in text)
        matched_dist = sum(1 for t in distinctive if t in text)
        rank = int(hit.get("rank") or 0)
        return (matched_dist, matched_all, -rank)

    ranked = sorted(hits, key=score_hit, reverse=True)
    return filter_relevant_pmb_hits(query, ranked)


def should_query_pmb_portal(
    question: str,
    evidences: list[dict[str, Any]],
    *,
    is_protocol_number: bool = False,
) -> bool:
    if not pmb_search_enabled():
        return False
    if is_protocol_number:
        return True
    if not evidences:
        return True
    return not phrase_covered_by_evidences(question, evidences)