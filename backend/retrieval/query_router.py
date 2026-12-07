"""Classificação da consulta → estratégia de retrieval."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from backend.retrieval.match_policy import distinctive_tokens, query_tokens
from backend.retrieval.query_parse import is_protocol_number_query

ACT_NUMBER_RE = re.compile(
    r"\b(?:Decreto(?:\s+Municipal)?|Portaria(?:\s+GS)?|Lei(?:\s+Municipal)?)\s*"
    r"(?:n[ºo°\.]*\s*)?(\d+[.\d]*/\d{4}|\d{4,}/\d{4})\b",
    re.IGNORECASE,
)


class QueryKind(str, Enum):
    PROTOCOL = "protocol"
    PHRASE = "phrase"
    ACT_NUMBER = "act_number"
    LEXICAL = "lexical"


@dataclass(frozen=True)
class QueryPlan:
    kind: QueryKind
    query: str
    prefer_pmb: bool
    match_policy: str
    reason: str


def classify(query: str) -> QueryPlan:
    """
    PROTOCOL — 5+ dígitos puros → portal PMB (paridade).
    ACT_NUMBER — decreto/portaria N/AAAA → PMB + local.
    PHRASE — 3+ tokens distintivos (nomes) → PMB com match estrito.
    LEXICAL — 1–2 palavras → FTS local; PMB só se local vazio.
    """
    text = (query or "").strip()
    if is_protocol_number_query(text):
        return QueryPlan(
            kind=QueryKind.PROTOCOL,
            query=text,
            prefer_pmb=True,
            match_policy="protocol_parity",
            reason="número de protocolo/processo (5+ dígitos)",
        )
    if ACT_NUMBER_RE.search(text):
        return QueryPlan(
            kind=QueryKind.ACT_NUMBER,
            query=text,
            prefer_pmb=True,
            match_policy="distinctive_tokens",
            reason="número de ato explícito",
        )
    dist = distinctive_tokens(text)
    tokens = query_tokens(text)
    if len(dist) >= 2 or len(tokens) >= 3:
        return QueryPlan(
            kind=QueryKind.PHRASE,
            query=text,
            prefer_pmb=True,
            match_policy="distinctive_tokens",
            reason="frase/nome com termos distintivos",
        )
    return QueryPlan(
        kind=QueryKind.LEXICAL,
        query=text,
        prefer_pmb=False,
        match_policy="lexical_fts",
        reason="consulta curta — FTS local primeiro",
    )