"""Busca híbrida (lexical + vetorial) — etapa 2."""

from __future__ import annotations

from typing import Any

from backend.retrieval.lexical_search import search_lexical


def search_hybrid(
    question: str,
    *,
    limit: int = 10,
    **filters: Any,
) -> list[dict[str, Any]]:
    """
    Etapa 1: delega apenas à busca lexical.

    Etapa 2: combinar FTS5 + embeddings com Reciprocal Rank Fusion (RRF).
    """
    return search_lexical(question, limit=limit, **filters)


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
