"""Política única de relevância (PMB + pós-filtro FTS)."""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Any

STOPWORDS = frozenset(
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
        "ao",
        "aos",
        "as",
        "os",
        "um",
    }
)

GENERIC_LEGAL = frozenset(
    {
        "exoneracao",
        "nomeacao",
        "designacao",
        "portaria",
        "decreto",
        "lei",
        "servidor",
        "servidora",
        "funcionario",
        "funcionaria",
        "ato",
        "publicacao",
        "diario",
        "oficial",
        "municipal",
        "secretaria",
        "comissao",
        "pedido",
        "contrato",
        "pregao",
        "edital",
        "resolucao",
        "homologacao",
        "autorizacao",
        "concessao",
        "aposentadoria",
        "licenca",
        "afastamento",
        "promocao",
        "remocao",
        "transferencia",
    }
)

POLICY_NAME = "distinctive_tokens"


def match_strict() -> bool:
    return os.getenv("OFICIO_MATCH_STRICT", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip().lower()


def query_tokens(question: str) -> list[str]:
    return [
        w
        for w in normalize(question).split()
        if len(w) > 2 and w not in STOPWORDS
    ]


def distinctive_tokens(question: str) -> list[str]:
    return [t for t in query_tokens(question) if t not in GENERIC_LEGAL]


def classify_token(token: str) -> str:
    t = normalize(token)
    if t in STOPWORDS or len(t) <= 2:
        return "STOP"
    if t in GENERIC_LEGAL:
        return "GENERIC_LEGAL"
    return "DISTINCTIVE"


def excerpt_from_text(text: str, query: str, *, limit: int = 420) -> str:
    """Recorte centrado no token distintivo mais longo (ex. sobrenome)."""
    compact = re.sub(r"\s+", " ", (text or "")).strip()
    if len(compact) <= limit:
        return compact
    lower = normalize(compact)
    anchors = distinctive_tokens(query) or query_tokens(query)
    # Preferir âncora longa para não centrar em 'ana' dentro de outros nomes.
    ordered = sorted(anchors, key=len, reverse=True)
    pos = -1
    for token in ordered:
        match = re.search(
            rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", lower
        )
        if match:
            pos = match.start()
            break
    if pos < 0:
        return compact[: limit - 1].rstrip() + "…"
    start = max(0, pos - limit // 4)
    snippet = compact[start : start + limit].strip()
    if start > 0:
        snippet = "…" + snippet
    if start + limit < len(compact):
        snippet = snippet.rstrip() + "…"
    return snippet


def score_hit(query: str, text: str) -> float:
    """
    Score: distintivos obrigatórios + bônus se o ato jurídico da query aparecer.
    Sem teto em 1.0 — listagens só com o nome ficam abaixo do ato (exonerar…).
    """
    tokens = query_tokens(query)
    if not tokens:
        return 0.0
    blob = normalize(text)
    if not blob:
        return 0.0
    distinctive = [t for t in tokens if t not in GENERIC_LEGAL]
    generic = [t for t in tokens if t in GENERIC_LEGAL]
    dist_hits = sum(1 for t in distinctive if token_in_text(t, blob))
    gen_hits = sum(1 for t in generic if legal_token_in_text(t, blob))
    if distinctive:
        base = dist_hits / len(distinctive)
        if not generic:
            return base
        return base + 0.35 * (gen_hits / len(generic))
    return gen_hits / len(tokens)


def token_in_text(token: str, blob: str) -> bool:
    """Match por palavra (evita 'ana' ∈ 'adriana')."""
    t = normalize(token)
    if not t or not blob:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", blob) is not None


def legal_stem(token: str) -> str:
    """Radical curto de termo jurídico (exoneração→exoner, nomeação→nomea)."""
    t = normalize(token)
    for suf in ("acoes", "acao", "coes", "cao", "mento"):
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            return t[: len(t) - len(suf)]
    return t


def legal_token_in_text(token: str, blob: str) -> bool:
    """
    Match de termo jurídico com radical (exoneração casa com 'exonerar'/'exonera').
    """
    if token_in_text(token, blob):
        return True
    stem = legal_stem(token)
    if len(stem) >= 5:
        return re.search(rf"(?<![a-z0-9]){re.escape(stem)}", blob) is not None
    return False


def query_generic_tokens(question: str) -> list[str]:
    return [t for t in query_tokens(question) if t in GENERIC_LEGAL]


def has_legal_context(query: str, text: str) -> bool:
    """True se o texto traz o ato jurídico pedido (quando a query o menciona)."""
    generics = query_generic_tokens(query)
    if not generics:
        return True
    blob = normalize(text)
    if not blob:
        return False
    return any(legal_token_in_text(t, blob) for t in generics)


def text_matches_policy(query: str, text: str, *, strict: bool | None = None) -> bool:
    """True se o trecho satisfaz a política (todos DISTINCTIVE no mesmo texto)."""
    use_strict = match_strict() if strict is None else strict
    distinctive = distinctive_tokens(query)
    blob = normalize(text)
    if not blob:
        return False
    if len(distinctive) >= 2:
        # Exige TODOS os distintivos no mesmo trecho (evita PDF só com sobrenome
        # coincidente em listagens enormes).
        if all(token_in_text(t, blob) for t in distinctive):
            return True
        if not use_strict:
            # Relaxado: sobrenome + ao menos um prenome.
            anchor = max(distinctive, key=len)
            others = [t for t in distinctive if t != anchor]
            if len(anchor) >= 5 and token_in_text(anchor, blob):
                return any(token_in_text(t, blob) for t in others)
        return False
    tokens = query_tokens(query)
    if len(tokens) >= 2:
        return all(token_in_text(t, blob) for t in tokens)
    if len(tokens) == 1:
        return token_in_text(tokens[0], blob)
    return True


def filter_hits_by_policy(
    query: str,
    hits: list[dict[str, Any]],
    *,
    text_key: str = "excerpt",
    strict: bool | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for hit in hits:
        text = f"{hit.get(text_key) or ''} {hit.get('title') or ''}"
        if text_matches_policy(query, text, strict=strict):
            out.append(hit)
    return out


def rank_hits_by_policy(
    query: str,
    hits: list[dict[str, Any]],
    *,
    text_key: str = "excerpt",
) -> list[dict[str, Any]]:
    def key(hit: dict[str, Any]) -> tuple[float, int]:
        text = f"{hit.get(text_key) or ''} {hit.get('title') or ''}"
        return (score_hit(query, text), -int(hit.get("rank") or 0))

    ranked = sorted(hits, key=key, reverse=True)
    return filter_hits_by_policy(query, ranked, text_key=text_key)