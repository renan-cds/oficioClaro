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
        # Ruído de chat que não deve virar âncora FTS/AND estrito
        "mais",
    }
)

# Tokens conversacionais que nunca são distintivos (ainda podem ir ao FTS via query bruta).
CHAT_NOISE = frozenset(
    {
        "diga",
        "dizer",
        "diz",
        "fale",
        "falar",
        "fala",
        "publico",  # “diga mais publico Nome” ≠ busca por “público”
        "favor",
        "pf",
        "pfv",
        "quero",
        "preciso",
        "mostra",
        "mostrar",
        "explica",
        "explicar",
        "busca",
        "buscar",
        "procure",
        "procurar",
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
    # Pontuação de frase fora; mantém / e . internos de atos (11.579/2017).
    stripped = re.sub(r"[^\w\s/.-]+", " ", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip().lower()
    return stripped


def query_tokens(question: str) -> list[str]:
    return [
        w.strip(".-")
        for w in normalize(question).split()
        if len(w.strip(".-")) > 2 and w.strip(".-") not in STOPWORDS
    ]


def distinctive_tokens(question: str) -> list[str]:
    return [
        t
        for t in query_tokens(question)
        if t not in GENERIC_LEGAL and t not in CHAT_NOISE
    ]


# Sobrenomes muito comuns no BR — péssimas âncoras de portal (top-50 poluído).
COMMON_NAME_TOKENS = frozenset(
    {
        "santos",
        "silva",
        "souza",
        "sousa",
        "oliveira",
        "costa",
        "pereira",
        "rodrigues",
        "almeida",
        "nascimento",
        "lima",
        "araujo",
        "fernandes",
        "carvalho",
        "gomes",
        "martins",
        "araujo",
        "ribeiro",
        "alves",
        "barbosa",
        "soares",
        "vieira",
        "souza",
        "ferreira",
        "junior",
        "neto",
        "filho",
    }
)


def pick_portal_anchors(question: str) -> list[str]:
    """
    Âncoras para segunda passagem no portal.
    Prefere prenome / token menos comum; evita 'santos'/'silva' como 1ª escolha.
    """
    tokens = distinctive_tokens(question)
    if not tokens:
        return []
    ranked = sorted(
        tokens,
        key=lambda t: (
            t in COMMON_NAME_TOKENS,
            -len(t),
            t,
        ),
    )
    out: list[str] = []
    for token in ranked:
        if len(token) < 4:
            continue
        # Nunca começar por sobrenome comum (santos/silva/costa): polui o top-50.
        if not out and token in COMMON_NAME_TOKENS:
            continue
        if token not in out:
            out.append(token)
    # Se só sobrou comum, aí sim usa (melhor que nada).
    if not out:
        for token in ranked:
            if len(token) >= 4 and token not in out:
                out.append(token)
    # Também tenta "prenome + último distintivo" (renan santos) se houver ≥2.
    if len(tokens) >= 2:
        pair = f"{tokens[0]} {tokens[-1]}"
        if pair not in out:
            out.append(pair)
    if len(tokens) >= 3:
        trio = " ".join(tokens[:3])
        if trio not in out:
            out.append(trio)
    return out[:4]


def classify_token(token: str) -> str:
    t = normalize(token)
    if t in STOPWORDS or len(t) <= 2:
        return "STOP"
    if t in GENERIC_LEGAL:
        return "GENERIC_LEGAL"
    return "DISTINCTIVE"


def _normalize_index_map(text: str) -> tuple[str, list[int]]:
    """
    Normaliza como `normalize`, mas devolve mapa índice_norm → índice_original.
    Evita centrar o excerpt no offset errado quando há acentos (exoneração vs
    exoneracao) — o bug cortava no meio da palavra e a validação rejeitava o ato.
    """
    norm_chars: list[str] = []
    index_map: list[int] = []
    for i, ch in enumerate(text or ""):
        for part in unicodedata.normalize("NFD", ch):
            if unicodedata.category(part) == "Mn":
                continue
            norm_chars.append(part.lower())
            index_map.append(i)
            break
    return "".join(norm_chars), index_map


def _excerpt_anchor_pos(lower: str, index_map: list[int], query: str) -> int:
    """
    Posição no texto original da melhor âncora da query.
    Prefere o nome completo em ordem (higino diego) para não centrar em
    homônimos adjacentes na lista (hiago / hiasmim).
    """
    anchors = distinctive_tokens(query) or query_tokens(query)
    if not anchors:
        return -1

    def _map(idx: int) -> int:
        if 0 <= idx < len(index_map):
            return index_map[idx]
        return idx

    # 1) Frase com todos os distintivos em ordem e perto (nome completo).
    if len(anchors) >= 2:
        parts = [re.escape(t) for t in anchors]
        # até ~40 chars entre tokens (lista densa de nomes ainda casa).
        gap = r"(?:.{0,40}?)"
        pattern = rf"(?<![a-z0-9]){parts[0]}(?![a-z0-9])"
        for part in parts[1:]:
            pattern += rf"{gap}(?<![a-z0-9]){part}(?![a-z0-9])"
        match = re.search(pattern, lower)
        if match:
            return _map(match.start())

    # 2) Token distintivo mais longo (sobrenome / prenome raro).
    for token in sorted(anchors, key=len, reverse=True):
        match = re.search(
            rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", lower
        )
        if match:
            return _map(match.start())
    return -1


def excerpt_from_text(text: str, query: str, *, limit: int = 420) -> str:
    """
    Recorte centrado na query — o nome buscado deve aparecer no começo do
    trecho (cards usam line-clamp de 2 linhas; contexto longo à esquerda
    escondia 'HIGINO DIEGO' atrás de HIAGO/HIASMIM).
    """
    compact = re.sub(r"\s+", " ", (text or "")).strip()
    if len(compact) <= limit:
        return compact
    lower, index_map = _normalize_index_map(compact)
    pos = _excerpt_anchor_pos(lower, index_map, query)
    if pos < 0:
        return compact[: limit - 1].rstrip() + "…"
    # Pouco contexto à esquerda: o match fica visível no clamp do card.
    left_pad = min(36, max(12, limit // 12))
    start = max(0, pos - left_pad)
    if start > 0:
        sp = compact.rfind(" ", 0, start + 1)
        if sp >= max(0, start - 24):
            start = sp + 1
    end = min(len(compact), start + limit)
    if end < len(compact):
        sp = compact.find(" ", end - 1)
        if sp != -1 and sp <= end + 40:
            end = sp
    snippet = compact[start:end].strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(compact):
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
    if distinctive:
        base = dist_hits / len(distinctive)
        # Nome completo em ordem vale mais que tokens espalhados.
        if len(distinctive) >= 2 and distinctive_ordered_near(query, text):
            base = max(base, 1.0)
        elif len(distinctive) >= 2:
            base *= 0.35
        if not generic:
            return base
        near = nearest_legal_name_distance(query, text)
        if near is not None and near <= 500:
            # Mais perto do nome → maior bônus (ato da pessoa, não de terceiros).
            proximity = 1.0 - (near / 500.0)
            bonus = base + 0.35 + 0.25 * proximity
            if "exoneracao" in generic and "exoneracao" in blob:
                bonus += 0.15
            elif "nomeacao" in generic and "nomeacao" in blob:
                bonus += 0.1
            return bonus
        gen_hits = sum(1 for t in generic if legal_token_in_text(t, blob))
        # Ato só longe do nome: bônus mínimo (ainda acima de listagem pura).
        return base + 0.05 * (gen_hits / len(generic))
    gen_hits = sum(1 for t in generic if legal_token_in_text(t, blob))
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


def nearest_legal_name_distance(query: str, text: str) -> int | None:
    """
    Distância mínima (chars normalizados) entre o sobrenome/âncora e o radical
    do ato jurídico. Evita página que cita o nome e, longe, outras exonerações.
    """
    generics = query_generic_tokens(query)
    distinctive = distinctive_tokens(query)
    if not generics or not distinctive:
        return None
    blob = normalize(text)
    if not blob:
        return None
    anchor = max(distinctive, key=len)
    name_positions = [
        m.start()
        for m in re.finditer(
            rf"(?<![a-z0-9]){re.escape(anchor)}(?![a-z0-9])", blob
        )
    ]
    if not name_positions:
        return None
    stem_positions: list[int] = []
    for gen in generics:
        if token_in_text(gen, blob):
            stem_positions.extend(
                m.start()
                for m in re.finditer(
                    rf"(?<![a-z0-9]){re.escape(normalize(gen))}(?![a-z0-9])",
                    blob,
                )
            )
        stem = legal_stem(gen)
        if len(stem) >= 5:
            stem_positions.extend(
                m.start()
                for m in re.finditer(rf"(?<![a-z0-9]){re.escape(stem)}", blob)
            )
    if not stem_positions:
        return None
    return min(abs(n - s) for n in name_positions for s in stem_positions)


def has_legal_context(
    query: str, text: str, *, window: int = 500
) -> bool:
    """True se o ato jurídico pedido aparece perto do nome (quando a query o pede)."""
    generics = query_generic_tokens(query)
    if not generics:
        return True
    dist = nearest_legal_name_distance(query, text)
    return dist is not None and dist <= window


# Janela máxima entre tokens consecutivos de um nome (permite "dos"/"da").
# 20 bloqueia "Renan Eric … da Costa … dos Santos" (pessoas distintas).
NAME_TOKEN_MAX_GAP = 20


def distinctive_ordered_near(
    query: str, text: str, *, max_gap: int = NAME_TOKEN_MAX_GAP
) -> bool:
    """
    Tokens distintivos na ordem da query, com gaps curtos.
    Bloqueia listagens onde 'Renan Eric', 'da Costa' e 'dos Santos' são pessoas
    diferentes na mesma página.
    """
    tokens = distinctive_tokens(query)
    if len(tokens) < 2:
        return bool(tokens) and token_in_text(tokens[0], text)
    blob = normalize(text)
    if not blob:
        return False
    # Frase colada (pulando stopwords já removidos) OU sequência ordenada.
    glued = " ".join(tokens)
    if glued in blob:
        return True
    # Também aceita a query normalizada completa se tiver partículas.
    full = normalize(query)
    # Remove genéricos jurídicos da frase completa para achar o nome.
    for g in query_generic_tokens(query):
        full = re.sub(rf"(?<![a-z0-9]){re.escape(g)}(?![a-z0-9])", " ", full)
    full = re.sub(r"\s+", " ", full).strip()
    if len(full) >= 8 and full in blob:
        return True

    positions: list[list[int]] = []
    for token in tokens:
        found = [
            m.start()
            for m in re.finditer(
                rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", blob
            )
        ]
        if not found:
            return False
        positions.append(found)

    def walk(idx: int, cursor: int) -> bool:
        if idx >= len(positions):
            return True
        for pos in positions[idx]:
            if pos < cursor:
                continue
            gap = pos - cursor if idx else 0
            # gap medido a partir do fim aproximado do token anterior
            if idx and gap > max_gap:
                continue
            token_len = len(tokens[idx])
            if walk(idx + 1, pos + token_len):
                return True
        return False

    return walk(0, 0)


def text_matches_policy(query: str, text: str, *, strict: bool | None = None) -> bool:
    """True se o trecho satisfaz a política (todos DISTINCTIVE no mesmo texto)."""
    use_strict = match_strict() if strict is None else strict
    distinctive = distinctive_tokens(query)
    blob = normalize(text)
    if not blob:
        return False
    if len(distinctive) >= 2:
        # Em modo estrito: mesma pessoa (ordem + proximidade), não tokens soltos.
        if use_strict:
            return distinctive_ordered_near(query, text)
        if all(token_in_text(t, blob) for t in distinctive):
            return True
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