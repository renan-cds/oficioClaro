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


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"\s+", " ", stripped).strip().lower()


def phrase_covered_by_evidences(question: str, evidences: list[dict[str, Any]]) -> bool:
    """True se o espelho local já parece conter a frase (ou todos os tokens longos)."""
    words = [w for w in _norm(question).split() if len(w) > 2]
    if len(words) < 2:
        return True
    blob = _norm(" ".join(item.get("text") or "" for item in evidences[:10]))
    if not blob:
        return False
    phrase = " ".join(words)
    if phrase in blob:
        return True
    return all(w in blob for w in words)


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