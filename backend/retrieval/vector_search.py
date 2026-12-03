"""Busca vetorial — etapa 2."""

from __future__ import annotations

from typing import Any


class VectorSearchNotEnabledError(RuntimeError):
    pass


def search_vector(question: str, *, limit: int = 10, **_filters: Any) -> list[dict[str, Any]]:
    raise VectorSearchNotEnabledError(
        "Busca vetorial entra na etapa 2, após BM25/FTS5 validar os três casos-ouro."
    )
