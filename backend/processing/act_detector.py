"""Detecção heurística opcional de tipo/número de ato (não inventar)."""

from __future__ import annotations

import re
from typing import Any

from backend.indexing.name_index import _indexable_tokens
from backend.processing.act_kind import classify_act_kind

YEAR_IN_TEXT = re.compile(r"(?:DE\s+)?\d{1,2}\s+DE\s+\w+\s+DE\s+(?:2\.)?(\d{4})", re.IGNORECASE)


def _with_year(number: str, text: str, fallback_year: str | None) -> str:
    if "/" in number:
        return number
    match = YEAR_IN_TEXT.search(text)
    year = match.group(1) if match else (fallback_year or "").split("-", 1)[0]
    return f"{number}/{year}" if year else number


ACT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Decreto Municipal",
        re.compile(
            r"DECRETO\s+N[ºo°\.\s]*([\d\.]+)",
            re.IGNORECASE,
        ),
    ),
    (
        "Decreto Municipal",
        re.compile(
            r"Decreto\s+Municipal\s+n[ºo°\.]*\s*([\d\.]+(?:/\d{4})?)",
            re.IGNORECASE,
        ),
    ),
    (
        "Portaria GS",
        re.compile(
            r"Portaria\s+GS\s+n[ºo°\.]*\s*([\d\.]+(?:/\d{4})?)",
            re.IGNORECASE,
        ),
    ),
    (
        "Portaria",
        re.compile(
            r"Portaria\s+n[ºo°\.]*\s*([\d\.]+(?:/\d{4})?)",
            re.IGNORECASE,
        ),
    ),
]


def detect_acts(text: str) -> list[dict[str, Any]]:
    """
    Identifica candidatos a atos no trecho.

    Metadados só são preenchidos quando o padrão aparece no texto.
    Confiança permanece média/baixa — validação posterior é obrigatória.
    """
    found: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for act_type, pattern in ACT_PATTERNS:
        for match in pattern.finditer(text):
            number = match.group(1).strip()
            key = (act_type, number)
            if key in seen:
                continue
            seen.add(key)
            found.append(
                {
                    "act_type": act_type,
                    "act_number": number,
                    "metadata_confidence": "medium",
                    "span": match.group(0),
                }
            )
    return found


def _fts_index_suffix(text: str) -> str:
    """I4: tokens distintivos + act_kind no texto indexado (FTS)."""
    kind = classify_act_kind(text)
    tokens = sorted(_indexable_tokens(text))[:14]
    parts: list[str] = []
    if kind != "outro":
        parts.append(kind)
    parts.extend(tokens)
    if not parts:
        return ""
    return "\n" + " ".join(parts)


def enrich_chunk_metadata(chunk: dict[str, Any]) -> dict[str, Any]:
    """Preenche act_type/act_number apenas se detectados no próprio texto."""
    base_text = chunk["text"]
    index_suffix = _fts_index_suffix(base_text)
    detected_text = base_text + index_suffix
    kind = classify_act_kind(base_text)
    detections = detect_acts(base_text)
    out = {
        **chunk,
        "text": detected_text,
        "department": kind if kind != "outro" else chunk.get("department"),
    }
    if not detections:
        return {
            **out,
            "act_type": chunk.get("act_type"),
            "act_number": chunk.get("act_number"),
            "metadata_confidence": chunk.get("metadata_confidence"),
        }

    primary = detections[0]
    pub = chunk.get("publication_date")
    number = _with_year(primary["act_number"], base_text, pub)
    return {
        **out,
        "act_type": primary["act_type"],
        "act_number": number,
        "metadata_confidence": primary["metadata_confidence"],
    }
