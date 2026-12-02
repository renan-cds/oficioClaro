"""Embeddings locais — adiado para a etapa 2."""

from __future__ import annotations

from typing import Any


class EmbeddingsNotEnabledError(RuntimeError):
    """Embeddings entram somente após BM25/FTS5 validar os três casos-ouro."""


def embed_texts(texts: list[str], model_name: str | None = None) -> Any:
    raise EmbeddingsNotEnabledError(
        "Embeddings locais (Sentence Transformers) estão adiados para a etapa 2. "
        "Valide primeiro a recuperação lexical dos três casos-ouro."
    )


def build_vector_index(*_args: Any, **_kwargs: Any) -> Any:
    raise EmbeddingsNotEnabledError(
        "Índice vetorial adiado. Use SQLite FTS5 na etapa 1."
    )
