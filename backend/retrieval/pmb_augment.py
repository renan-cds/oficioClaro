"""Quando usar o portal PMB além do espelho local (wrapper sobre match_policy)."""

from __future__ import annotations

import os
from typing import Any

from backend.retrieval.match_policy import (
    POLICY_NAME,
    distinctive_tokens,
    filter_hits_by_policy,
    normalize,
    query_tokens,
    rank_hits_by_policy,
    score_hit,
    text_matches_policy,
)

# Reexport para compatibilidade
__all__ = [
    "POLICY_NAME",
    "distinctive_tokens",
    "filter_relevant_pmb_hits",
    "phrase_covered_by_evidences",
    "pmb_search_enabled",
    "query_tokens",
    "rank_pmb_hits",
    "score_hit",
    "should_query_pmb_portal",
]


def pmb_search_enabled() -> bool:
    return os.getenv("OFICIO_PMB_SEARCH", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def phrase_covered_by_evidences(question: str, evidences: list[dict[str, Any]]) -> bool:
    full = normalize(question)
    parts = full.split()
    if len(parts) < 2:
        return True
    if len(parts) >= 3:
        for item in evidences[:10]:
            text = normalize(item.get("text") or "")
            if text and full in text:
                return True
        return False
    for item in evidences[:10]:
        if text_matches_policy(question, item.get("text") or ""):
            return True
    return False


def filter_relevant_pmb_hits(query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return filter_hits_by_policy(query, hits, text_key="excerpt")


def rank_pmb_hits(query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return rank_hits_by_policy(query, hits, text_key="excerpt")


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