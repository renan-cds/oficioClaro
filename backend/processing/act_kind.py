"""Classificação de tipo de ato e estágio de ciclo de vida funcional (I6 + v2)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_EXONER = re.compile(r"\bexoner", re.IGNORECASE)
_APOSENT = re.compile(r"\baposentad|\baposenta(?:r|do|da|doria)\b", re.IGNORECASE)
_DESLIGAMENTO = re.compile(
    r"\bdemiss[aã]o\b|\bdemit(?:e|ido|ida|ir)\b|\bvac[aâ]ncia\b|"
    r"\bdesligamento\b|\brescis[aã]o\s+(?:de\s+contrato|contratual)\b|\bfalecimento\b",
    re.IGNORECASE,
)
_POSSE = re.compile(
    r"\btermo\s+de\s+posse\b|\bemposs[aeo]|\bempossad[oa]\b|\btomou\s+posse\b|"
    r"\bentrou\s+em\s+exerc[ií]cio\b|\bposse\b",
    re.IGNORECASE,
)
_NOMEAC = re.compile(
    r"\bnomei[ae]|\bnomea|\bnomeaç|\bnomeac|\bconvoca|\bconvocad[oa]\b|\badmiss[aã]o\b",
    re.IGNORECASE,
)
_REMOCAO = re.compile(
    r"\bremo[cç][aã]o\b|\bremovid[oa]\b|\brelota[cç][aã]o\b|\bremanejament|\btransfer[eê]ncia\b",
    re.IGNORECASE,
)
_DESIGNAC = re.compile(
    r"\bdesigna(?:r|m|d[oa])?\b|\bdesigna[cç][aã]o\b",
    re.IGNORECASE,
)
_CONCURSO = re.compile(
    r"\bconcurso\s+p[uú]blico\b|\bprocesso\s+seletivo\b|\bedital\b|"
    r"\bhomologa[cç][aã]o\b|\bclassifica[cç][aã]o\b",
    re.IGNORECASE,
)
_PORTARIA = re.compile(r"\bportaria\b", re.IGNORECASE)
_DECRETO = re.compile(r"\bdecreto\b", re.IGNORECASE)
_ATA = re.compile(r"\bata\b", re.IGNORECASE)

_NEGATE_EXIT_RE = re.compile(
    r"\b(?:deix[oa]\s+de\s+exonerar|torna\s+sem\s+efeito\s+a\s+exonera[cç][aã]o|"
    r"indefere\s+(?:o\s+pedido\s+de\s+)?exonera[cç][aã]o)\b",
    re.IGNORECASE,
)
_ANNUL_ENTRY_RE = re.compile(
    r"\b(?:torna\s+sem\s+efeito\s+(?:a\s+)?(?:nomea[cç][aã]o|posse|admiss[aã]o|convoca[cç][aã]o)|"
    r"sem\s+efeito\s+(?:a\s+)?(?:nomea[cç][aã]o|posse))\b",
    re.IGNORECASE,
)
_VAGA_CAUSE_RE = re.compile(
    r"\b(?:em\s+virtude\s+d[oa]|em\s+decorr[eê]ncia\s+d[oa]|em\s+vaga\s+decorrente\s+d[oa]|"
    r"em\s+substitui[cç][aã]o\s+a[o]?)\b",
    re.IGNORECASE,
)

LIFECYCLE_STAGE_ORDER: dict[str, int] = {
    "concurso": 1,
    "nomeacao": 2,
    "posse": 3,
    "designacao": 4,
    "remocao": 5,
    "permanencia": 6,
    "exoneracao": 7,
    "aposentadoria": 8,
    "desligamento": 9,
    "portaria": 10,
    "decreto": 11,
    "ata": 12,
    "outro": 13,
}

LIFECYCLE_LABELS: dict[str, str] = {
    "concurso": "Concurso / Edital",
    "nomeacao": "Nomeação / Convocação",
    "posse": "Posse / Exercício",
    "designacao": "Designação",
    "remocao": "Remoção / Relotação",
    "permanencia": "Permanência / Sem efeito exoneração",
    "exoneracao": "Exoneração",
    "aposentadoria": "Aposentadoria",
    "desligamento": "Desligamento / Vacância",
    "portaria": "Portaria",
    "decreto": "Decreto",
    "ata": "Ata",
    "outro": "Publicação",
}

LIFECYCLE_POLARITY: dict[str, str] = {
    "concurso": "concurso",
    "nomeacao": "entry",
    "posse": "entry",
    "designacao": "entry",
    "permanencia": "entry",
    "remocao": "transfer",
    "exoneracao": "exit",
    "aposentadoria": "exit",
    "desligamento": "exit",
    "portaria": "neutral",
    "decreto": "neutral",
    "ata": "neutral",
    "outro": "neutral",
}


def _strip_accents_lower(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()


def classify_act_kind(text: str) -> str:
    t = text or ""
    if _EXONER.search(t):
        return "exoneracao"
    if _APOSENT.search(t):
        return "aposentadoria"
    if _DESLIGAMENTO.search(t):
        return "desligamento"
    if _POSSE.search(t):
        return "posse"
    if _NOMEAC.search(t):
        return "nomeacao"
    if _REMOCAO.search(t):
        return "remocao"
    if _DESIGNAC.search(t):
        return "designacao"
    if _CONCURSO.search(t):
        return "concurso"
    if _PORTARIA.search(t):
        return "portaria"
    if _DECRETO.search(t):
        return "decreto"
    if _ATA.search(t):
        return "ata"
    return "outro"


def _kind_from_clause(clause: str) -> str | None:
    if _NEGATE_EXIT_RE.search(clause):
        return "permanencia"
    if _ANNUL_ENTRY_RE.search(clause):
        return "desligamento"
    kind = classify_act_kind(clause)
    if kind in {
        "exoneracao",
        "aposentadoria",
        "desligamento",
        "posse",
        "nomeacao",
        "remocao",
        "designacao",
        "concurso",
    }:
        return kind
    return None


def _entity_clause_windows(text: str, entity_name: str) -> list[str]:
    """Recorta janelas locais ao redor da entidade para evitar contaminação por terceiros."""
    norm_entity = re.sub(r"\s+", " ", _strip_accents_lower(entity_name)).strip()
    if not norm_entity:
        return []
    # Mapeia texto sem acentos preservando índices aproximadamente iguais em len.
    norm_text = _strip_accents_lower(text)
    if norm_entity not in norm_text:
        return []

    windows: list[str] = []
    start_at = 0
    while True:
        idx = norm_text.find(norm_entity, start_at)
        if idx < 0:
            break
        end_idx = idx + len(norm_entity)
        before_raw = text[max(0, idx - 180) : idx]
        after_raw = text[end_idx : min(len(text), end_idx + 140)]

        # Não atravessa quebra de linha longa ou ponto final no prefixo imediato,
        # exceto quando o prefixo curto for apenas item numerado ("1. ").
        for sep in (".\n", ".\r", ". "):
            pos = before_raw.rfind(sep)
            if pos >= 0 and len(before_raw) - pos > 12:
                before_raw = before_raw[pos + len(sep) :]

        # Se depois do nome vier "em virtude da exoneração de Fulano", corta antes disso
        # para que a exoneração do substituído não contamine o nomeado.
        cause_after = _VAGA_CAUSE_RE.search(after_raw)
        if cause_after:
            after_raw = after_raw[: cause_after.start()]
        else:
            nl = after_raw.find("\n")
            if nl >= 0:
                after_raw = after_raw[:nl]

        # Se houver "em virtude da exoneração de <ESTE NOME>" antes, foca da causa até o nome.
        cause_before = None
        for m in _VAGA_CAUSE_RE.finditer(before_raw):
            cause_before = m
        if cause_before:
            focused = before_raw[cause_before.start() :] + text[idx:end_idx] + after_raw
            windows.append(focused)
        else:
            windows.append(before_raw + text[idx:end_idx] + after_raw)

        start_at = end_idx
    return windows


def classify_lifecycle_event(
    text: str,
    *,
    entity_name: str | None = None,
) -> dict[str, Any]:
    """Classifica o evento funcional (opcionalmente focado em uma pessoa)."""
    raw = text or ""
    kind: str | None = None

    if entity_name:
        for window in _entity_clause_windows(raw, entity_name):
            local_kind = _kind_from_clause(window)
            if local_kind:
                kind = local_kind
                break

    if kind is None:
        if _NEGATE_EXIT_RE.search(raw):
            kind = "permanencia"
        elif _ANNUL_ENTRY_RE.search(raw):
            kind = "desligamento"
        else:
            kind = classify_act_kind(raw)

    return {
        "kind": kind,
        "label": LIFECYCLE_LABELS.get(kind, "Publicação"),
        "polarity": LIFECYCLE_POLARITY.get(kind, "neutral"),
        "stage_rank": LIFECYCLE_STAGE_ORDER.get(kind, 13),
    }