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