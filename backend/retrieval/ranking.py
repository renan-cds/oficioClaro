"""Ranking lexical com folga de score."""

from __future__ import annotations

import re
from typing import Any

MIN_SCORE_RATIO = 0.15
GROUP_GAP_RATIO = 3.0

TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ0-9]+", re.UNICODE)


def filter_by_score_gap(
    results: list[dict[str, Any]],
    *,
    min_ratio: float = MIN_SCORE_RATIO,
) -> list[dict[str, Any]]:
    if not results:
        return []
    best = max(float(item.get("score") or 0.0) for item in results)
    if best <= 0:
        return results[:1]
    floor = best * min_ratio
    return [item for item in results if float(item.get("score") or 0.0) >= floor]


def _group_key(item: dict[str, Any]) -> tuple[Any, ...]:
    return (
        item.get("document_id"),
        item.get("page_number"),
        item.get("act_number") or item.get("chunk_id"),
    )


def group_top_evidences(
    evidences: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], float]]:
    """Agrupa por ato/página e retorna (representante, score máximo) ordenado."""
    groups: dict[tuple[Any, ...], tuple[dict[str, Any], float]] = {}
    for item in evidences:
        key = _group_key(item)
        score = float(item.get("score") or 0.0)
        if key not in groups or score > groups[key][1]:
            groups[key] = (item, score)
    return sorted(groups.values(), key=lambda pair: pair[1], reverse=True)


def question_terms(question: str) -> list[str]:
    tokens = [t.lower() for t in TOKEN_RE.findall(question) if len(t) > 3]
    return tokens


def evidence_matches_question(item: dict[str, Any], question: str) -> bool:
    terms = question_terms(question)
    if not terms:
        return True
    blob = (item.get("text") or "").lower()
    hits = sum(1 for term in terms if term in blob)
    return hits >= max(1, len(terms) // 4)


def should_return_found(
    groups: list[tuple[dict[str, Any], float]],
    question: str,
) -> bool:
    if len(groups) == 1:
        return evidence_matches_question(groups[0][0], question)
    if len(groups) < 2:
        return False
    top_score = groups[0][1]
    second_score = groups[1][1]
    if second_score <= 0:
        return True
    if top_score < second_score * GROUP_GAP_RATIO:
        return False
    return evidence_matches_question(groups[0][0], question)