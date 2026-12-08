"""Extrai números indexáveis (protocolo, ato) do texto das páginas."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable

ACT_NUMBER_RE = re.compile(
    r"\b(\d+[.\d]*/\d{4}|\d{4,}/\d{4})\b",
    re.IGNORECASE,
)
# Sequências com separadores que podem ser protocolo (ex.: 37.135, 37-135/2024).
DIGIT_CLUSTER_RE = re.compile(
    r"(?<![A-Za-zÀ-ÿ])(\d[\d.\s\-/]{3,}\d)(?![A-Za-zÀ-ÿ])",
)
MATRICULA_RE = re.compile(
    r"\b(?:matr[íi]cula|matr\.?)\s*[:nºo°\.]*\s*(\d{4,})\b",
    re.IGNORECASE,
)


def digits_only(value: str) -> str:
    return re.sub(r"\D", "", value)


def normalize_lookup_term(term: str) -> str:
    """Chave de busca do localizador (dígitos ou ato compactado)."""
    text = term.strip()
    if not text:
        return ""
    act = ACT_NUMBER_RE.fullmatch(text)
    if act:
        return digits_only(act.group(1)).lstrip("0") or digits_only(act.group(1))
    if re.fullmatch(r"[\d.\s\-/]+", text):
        d = digits_only(text)
        return d.lstrip("0") or d
    return re.sub(r"\s+", " ", text.lower())


def _identifier_id(
    document_id: str, page_number: int, kind: str, value_norm: str
) -> str:
    raw = f"{document_id}|{page_number}|{kind}|{value_norm}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def extract_from_text(text: str) -> list[tuple[str, str, str]]:
    """
    Retorna tuplas (kind, value_raw, value_norm).
    kind: protocol | act_number
    """
    seen: set[tuple[str, str]] = set()
    out: list[tuple[str, str, str]] = []

    def add(kind: str, raw: str, norm: str) -> None:
        if not norm or len(norm) < 4:
            return
        key = (kind, norm)
        if key in seen:
            return
        seen.add(key)
        out.append((kind, raw, norm))

    for match in ACT_NUMBER_RE.finditer(text):
        raw = match.group(1)
        norm = digits_only(raw.split("/")[0])
        if len(norm) >= 3:
            add("act_number", raw, norm)

    for match in DIGIT_CLUSTER_RE.finditer(text):
        raw = match.group(1).strip()
        stem = raw
        if "/" in raw:
            left, _, right = raw.partition("/")
            if re.fullmatch(r"\d{4}", right.strip()):
                stem = left.strip()
        norm = digits_only(stem)
        if len(norm) >= 5:
            add("protocol", raw, norm.lstrip("0") or norm)
        elif len(norm) >= 4 and "." in stem:
            add("protocol", raw, norm.lstrip("0") or norm)

    for match in MATRICULA_RE.finditer(text):
        raw = match.group(0).strip()
        norm = digits_only(match.group(1))
        if len(norm) >= 4:
            add("matricula", raw, norm.lstrip("0") or norm)

    return out


def identifiers_for_page(
    document_id: str,
    page_number: int,
    text: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for kind, value_raw, value_norm in extract_from_text(text):
        rows.append(
            {
                "identifier_id": _identifier_id(
                    document_id, page_number, kind, value_norm
                ),
                "document_id": document_id,
                "page_number": page_number,
                "kind": kind,
                "value_raw": value_raw,
                "value_norm": value_norm,
            }
        )
    return rows


def identifiers_for_document(document: dict[str, Any]) -> Iterable[dict[str, Any]]:
    doc_id = document["document_id"]
    for page in document.get("pages") or []:
        text = page.get("text") or ""
        if not text.strip():
            continue
        page_no = int(page["page_number"])
        yield from identifiers_for_page(doc_id, page_no, text)