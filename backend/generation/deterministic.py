"""Resposta determinística sem LLM — modo padrão da etapa 1 / demonstração pública."""

from __future__ import annotations

import re
from typing import Any

from backend.ingestion.metadata import format_edition_display
from backend.indexing.scope import build_scope_note, partial_corpus_hint
from backend.retrieval.match_policy import (
    distinctive_tokens,
    excerpt_from_text,
    normalize,
    score_hit,
    token_in_text,
)
from backend.retrieval.query_guard import assess_query_guard
from backend.retrieval.query_parse import is_protocol_number_query
from backend.retrieval.ranking import group_top_evidences, should_return_found


def _rescore_evidences(
    question: str, evidences: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Alinha score ao match_policy (ato perto do nome > listagem)."""
    out: list[dict[str, Any]] = []
    for item in evidences:
        row = dict(item)
        text = row.get("text") or row.get("excerpt") or ""
        if text:
            # Substitui score FTS/espelho: senão listagens com 100.0 vencem o ato.
            row["score"] = score_hit(question, text)
        out.append(row)
    return out

VAGUE_RE = re.compile(
    r"(preciso daquela|daquela publicação|aquela publicação|me ajuda|"
    r"documento antigo|publicação antiga)\b",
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


def _excerpt_for_query(text: str, query: str, *, limit: int = 420) -> str:
    """Recorte centrado nas palavras da busca (não no início do PDF/página)."""
    return excerpt_from_text(text or "", query or "", limit=limit)


def _excerpt_covers_query(excerpt: str, query: str) -> bool:
    """True se o trecho já contém pelo menos um token distintivo da query."""
    anchors = distinctive_tokens(query) or []
    if not anchors:
        return bool((excerpt or "").strip())
    blob = normalize(excerpt or "")
    return any(token_in_text(t, blob) for t in anchors)


def _act_from_evidence(item: dict[str, Any], query: str = "") -> dict[str, Any]:
    edition = item.get("edition")
    edition_label = item.get("edition_label")
    page = item.get("page_number")
    base_url = item.get("source_url")
    pdf_url = item.get("pdf_url")
    if pdf_url:
        source_link = pdf_url
    elif base_url and page is not None:
        source_link = f"{base_url}#page={page}"
    else:
        source_link = base_url
    raw_text = item.get("text") or item.get("excerpt") or ""
    existing = (item.get("excerpt") or "").strip()
    # Preferir excerpt já centrado na query; senão recortar do texto completo.
    if query and existing and _excerpt_covers_query(existing, query):
        excerpt = _excerpt_for_query(existing, query)
    elif query and raw_text:
        excerpt = _excerpt_for_query(raw_text, query)
    else:
        excerpt = _excerpt_for_query(raw_text or existing, query)
    return {
        "act_type": item.get("act_type"),
        "act_number": item.get("act_number"),
        "title": item.get("title"),
        "act_date": None,
        "publication_date": item.get("publication_date"),
        "edition": edition,
        "edition_label": edition_label,
        "page_number": item.get("page_number"),
        "page_count": item.get("page_count"),
        "excerpt": excerpt,
        "document_id": item.get("document_id"),
        "source_url": source_link,
        "chunk_ids": [cid for cid in [item.get("chunk_id")] if cid],
        "revoked": None,
        "revocation_note": None,
        "provenance": item.get("provenance")
        or ("pmb" if item.get("extraction_method") == "pmb_portal" else "local"),
        "enriched": bool(item.get("enriched")),
        "enrichment_source": item.get("enrichment_source"),
    }


def build_deterministic_response(
    question: str,
    evidences: list[dict[str, Any]],
) -> dict[str, Any]:
    scope = build_scope_note()

    guard = assess_query_guard(question)
    if guard.blocked:
        return {
            "status": guard.status,
            "answer": guard.answer,
            "acts": [],
            "confidence": "none",
            "refusal_reason": guard.refusal_reason,
            "scope_note": scope,
            "clarification_prompt": guard.clarification_prompt,
        }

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

    if not evidences:
        if VAGUE_RE.search(question.strip()) or (
            len(question.strip()) < 12 and not is_protocol_number_query(question)
        ):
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
        ).lower()
        stems = {number.split("/")[0].lower() for number in explicit_numbers}
        if not any(
            number.lower() in evidence_blob or stem in evidence_blob
            for number, stem in zip(explicit_numbers, stems, strict=True)
        ):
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

    if evidences and all(
        item.get("extraction_method") == "pmb_portal" for item in evidences
    ):
        acts = [_act_from_evidence(item, question) for item in evidences[:20]]
        plural = len(acts) != 1
        return {
            "status": "ambiguous" if plural else "found",
            "answer": "",
            "acts": acts,
            "confidence": "high",
            "refusal_reason": None,
            "scope_note": scope,
            "clarification_prompt": (
                "Abra o PDF oficial para confirmar o contexto."
                if plural
                else None
            ),
        }

    groups = group_top_evidences(_rescore_evidences(question, evidences))
    # Até 20 citações distintas — nomes aparecem em vários DOs; o antigo teto
    # de 5 descartava hits reais com score FTS menor que o espelho.
    acts = [_act_from_evidence(item, question) for item, _score in groups[:20]]

    if is_protocol_number_query(question):
        term = question.strip()
        protocol_acts: list[dict[str, Any]] = []
        seen_pages: set[tuple[str, int | None]] = set()
        for item in evidences:
            if term not in (item.get("text") or ""):
                continue
            key = (item.get("document_id") or "", item.get("page_number"))
            if key in seen_pages:
                continue
            seen_pages.add(key)
            protocol_acts.append(_act_from_evidence(item, question))
            if len(protocol_acts) >= 12:
                break
        if not protocol_acts:
            protocol_acts = acts
        plural = len(protocol_acts) != 1
        return {
            "status": "ambiguous" if plural else "found",
            "answer": (
                f"{'Foram' if plural else 'Foi'} encontrada{'s' if plural else ''} "
                f"{len(protocol_acts)} ocorrência{'s' if plural else ''} do número {term} "
                f"no espelho local do DOM (não é número de edição). "
                f"{partial_corpus_hint()}"
            ),
            "acts": protocol_acts,
            "confidence": "low",
            "refusal_reason": None,
            "scope_note": scope,
            "clarification_prompt": (
                "Para o arquivo completo da PMB, use o portal oficial com o mesmo termo."
                if plural
                else None
            ),
        }

    if should_return_found(groups, question):
        act = acts[0]
        label = " ".join(
            part for part in [act.get("act_type"), act.get("act_number")] if part
        ) or "Ato localizado"
        edition_text = format_edition_display(act.get("edition"), act.get("edition_label"))
        return {
            "status": "found",
            "answer": (
                f"{label} encontrado na {edition_text} "
                f"(página {act['page_number']}). "
                "Abra o PDF oficial para verificar o texto completo."
            ),
            "acts": [act],
            "confidence": "medium" if act.get("act_number") else "low",
            "refusal_reason": None,
            "scope_note": scope,
            "clarification_prompt": None,
        }

    n = len(acts)
    lead = acts[0] if acts else {}
    lead_ed = format_edition_display(
        lead.get("edition"), lead.get("edition_label")
    )
    lead_page = lead.get("page_number")
    lead_bit = ""
    if lead_ed and lead_page is not None:
        lead_bit = f" O mais alinhado à pergunta está na {lead_ed} (página {lead_page})."
    if n == 1:
        head = "Encontrei 1 publicação candidata no espelho/portal do DOM."
    else:
        head = f"Encontrei {n} publicações candidatas no espelho/portal do DOM."
    return {
        "status": "ambiguous",
        "answer": (
            f"{head}{lead_bit} "
            "Confira os links oficiais abaixo — não uni atos distintos num só resultado."
        ),
        "acts": acts,
        "confidence": "low",
        "refusal_reason": None,
        "scope_note": scope,
        "clarification_prompt": (
            "Indique o tipo/número do ato (ex.: exoneração) ou o ano para afunilar."
        ),
    }