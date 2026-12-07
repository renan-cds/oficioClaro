"""Busca híbrida (lexical + vetorial) — etapa 2."""

from __future__ import annotations

import os
from typing import Any


def _stage2_available() -> bool:
    try:
        from backend.indexing.embeddings import hybrid_search_enabled

        return hybrid_search_enabled()
    except Exception:  # noqa: BLE001
        return False

from backend.retrieval.lexical_search import search_lexical
from backend.retrieval.ranking import filter_by_score_gap


def search_hybrid(
    question: str,
    *,
    limit: int = 10,
    fast_search: bool | None = None,
    relax_score_gap: bool = False,
    **filters: Any,
) -> list[dict[str, Any]]:
    """
    Busca lexical com corte por folga de score.
    Quando a etapa 2 estiver habilitada, combina com vetores (RRF).
    """
    lexical_hits = search_lexical(question, limit=limit, **filters)
    lexical = lexical_hits if relax_score_gap else filter_by_score_gap(lexical_hits)
    if fast_search is None:
        fast_search = os.getenv("OFICIO_CLARO_FAST_SEARCH", "0") == "1"
    if fast_search:
        return lexical
    if _stage2_available():
        try:
            from backend.indexing.embeddings import search_vector_embeddings

            vector = filter_by_score_gap(
                search_vector_embeddings(question, limit=limit, **filters)
            )
            return reciprocal_rank_fusion([lexical, vector], limit=limit)
        except Exception:  # noqa: BLE001
            return lexical
    return lexical


def reciprocal_rank_fusion(
    result_lists: list[list[dict[str, Any]]],
    *,
    k: int = 60,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """RRF simples para uso futuro na etapa 2."""
    scores: dict[str, float] = {}
    payload: dict[str, dict[str, Any]] = {}
    for results in result_lists:
        for rank, item in enumerate(results, start=1):
            chunk_id = item["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            payload[chunk_id] = item
    ordered = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    fused: list[dict[str, Any]] = []
    for chunk_id, score in ordered[:limit]:
        item = dict(payload[chunk_id])
        item["score"] = score
        fused.append(item)
    return fused