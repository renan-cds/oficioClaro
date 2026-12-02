"""Resposta determinística sem LLM — modo padrão da etapa 1 / demonstração pública."""

from __future__ import annotations

import re
from typing import Any

VAGUE_RE = re.compile(
    r"^(preciso daquela|aquela publicação|me ajuda|documento antigo)\b",
    re.IGNORECASE,
)
INTERNAL_RE = re.compile(
    r"\b(of[ií]cio interno|whatsapp|e-?mail interno|pasta do setor)\b",
    re.IGNORECASE,
)
OTHER_CITY_RE = re.compile(
    r"\b(s[aã]o paulo|campinas|botucatu|ja[uú]|agudos)\b",
    re.IGNORECASE,
)
EXPLICIT_ACT_NUMBER_RE = re.compile(
    r"\b(?:Decreto(?:\s+Municipal)?|Portaria(?:\s+GS)?)\s*"
    r"(?:n[ºo°\.]*\s*)?(\d+[.\d]*/\d{4}|\d{4,}/\d{4})\b",
    re.IGNORECASE,
)


def _excerpt(text: str, limit: int = 420) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"


def build_deterministic_response(
    question: str,
    evidences: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Monta resposta estruturada a partir dos chunks recuperados.

    Não inventa metadados: usa apenas o que veio das evidências.
    """
    scope = "DOM Bauru — corpus da etapa 1 (3 edições dos casos-ouro)"

    if INTERNAL_RE.search(question):
        return {
            "status": "not_found",
            "answer": (
                "Documentos internos (ofícios, e-mails, pastas de setor) "
                "não fazem parte do corpus. O Ofício Claro pesquisa apenas "
                "publicações oficiais do Diário Oficial do Município de Bauru."
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "out_of_scope_internal",
            "scope_note": scope,
            "clarification_prompt": (
                "Se houver um ato publicado no DOM (decreto, portaria, nomeação), "
                "descreva o assunto ou informe tipo/número."
            ),
        }

    if OTHER_CITY_RE.search(question) and "bauru" not in question.lower():
        return {
            "status": "needs_clarification",
            "answer": (
                "O corpus atual cobre apenas o Diário Oficial do Município de Bauru. "
                "Atos de outros municípios estão fora do escopo desta versão."
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "wrong_municipality",
            "scope_note": scope,
            "clarification_prompt": "Reformule a consulta restringindo ao município de Bauru.",
        }

    if VAGUE_RE.search(question.strip()) or len(question.strip()) < 20:
        return {
            "status": "needs_clarification",
            "answer": (
                "A consulta está ampla demais para localizar um ato específico. "
                "Informe assunto, tipo de ato, período aproximado ou palavras-chave."
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "vague_query",
            "scope_note": scope,
            "clarification_prompt": (
                "Ex.: 'portaria da sala de situação das arboviroses' "
                "ou 'decreto de nomeação do Conselho Municipal de Saúde'."
            ),
        }

    if not evidences:
        return {
            "status": "not_found",
            "answer": (
                "Não localizei o documento no corpus disponível do "
                "Diário Oficial do Município de Bauru. Isso não prova que o ato "
                "inexista no município — apenas que não foi encontrado neste índice."
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "no_evidence",
            "scope_note": scope,
            "clarification_prompt": (
                "Tente incluir tipo de ato, número, secretaria ou um termo mais específico."
            ),
        }

    explicit_numbers = {
        match.group(1) for match in EXPLICIT_ACT_NUMBER_RE.finditer(question)
    }
    if explicit_numbers:
        evidence_blob = " ".join(
            f"{item.get('act_number') or ''} {item.get('text') or ''}" for item in evidences
        )
        if not any(number in evidence_blob for number in explicit_numbers):
            requested = ", ".join(sorted(explicit_numbers))
            return {
                "status": "not_found",
                "answer": (
                    f"Não localizei o ato {requested} no corpus indexado do "
                    "Diário Oficial do Município de Bauru. Nenhum número foi inventado."
                ),
                "acts": [],
                "confidence": "none",
                "refusal_reason": "explicit_number_not_found",
                "scope_note": scope,
                "clarification_prompt": (
                    "Confira o número/ano ou descreva o assunto sem o número."
                ),
            }

    # Agrupa evidências por (document_id, page_number, act_number)
    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    for item in evidences:
        key = (
            item.get("document_id"),
            item.get("page_number"),
            item.get("act_number") or item.get("chunk_id"),
        )
        if key not in groups:
            groups[key] = {
                "act_type": item.get("act_type"),
                "act_number": item.get("act_number"),
                "title": None,
                "act_date": None,
                "publication_date": item.get("publication_date"),
                "edition": item.get("edition"),
                "page_number": item.get("page_number"),
                "page_count": item.get("page_count"),
                "excerpt": _excerpt(item.get("text", "")),
                "document_id": item.get("document_id"),
                "source_url": item.get("pdf_url")
                or f"{item.get('source_url')}#page={item.get('page_number')}",
                "chunk_ids": [item.get("chunk_id")],
                "revoked": None,
                "revocation_note": None,
            }
        else:
            chunk_id = item.get("chunk_id")
            if chunk_id and chunk_id not in groups[key]["chunk_ids"]:
                groups[key]["chunk_ids"].append(chunk_id)

    acts = list(groups.values())
    if len(acts) == 1:
        act = acts[0]
        label = " ".join(
            part for part in [act.get("act_type"), act.get("act_number")] if part
        ) or "Ato localizado"
        return {
            "status": "found",
            "answer": (
                f"{label} encontrado na edição {act['edition']} "
                f"(página {act['page_number']}). "
                "Abra o PDF oficial para verificar o texto completo."
            ),
            "acts": acts,
            "confidence": "medium" if act.get("act_number") else "low",
            "refusal_reason": None,
            "scope_note": scope,
            "clarification_prompt": None,
        }

    return {
        "status": "ambiguous",
        "answer": (
            "Encontrei mais de um trecho candidato. Confira as referências abaixo "
            "e refine a consulta se necessário — não uni atos distintos."
        ),
        "acts": acts[:5],
        "confidence": "low",
        "refusal_reason": None,
        "scope_note": scope,
        "clarification_prompt": (
            "Indique o tipo/número do ato ou um detalhe que diferencie os candidatos."
        ),
    }
