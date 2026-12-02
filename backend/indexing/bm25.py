"""
Ponto de extensão BM25.

Na etapa 1 a busca lexical usa SQLite FTS5 (ver retrieval/lexical_search.py
e docs/decisions.md). Uma implementação BM25 pura pode substituir ou
complementar o FTS5 depois da validação dos casos-ouro.
"""

from __future__ import annotations


def search_bm25(*_args, **_kwargs):
    raise NotImplementedError(
        "Use backend.retrieval.lexical_search.search_lexical (SQLite FTS5) na etapa 1."
    )
