"""Sintetizador temporal com citações [E1]..[Ek] e validador anti-alucinação (v2)."""

from __future__ import annotations

import os
import re
from typing import Any

from backend.api.pdf_urls import (
    download_url,
    local_pdf_path,
    official_source_url,
    viewer_url,
)
from backend.generation.groq_http import clean_groq_api_key, groq_chat_completion
from backend.ingestion.metadata import format_edition_display
from backend.retrieval.chat_planner import ChatPlan
from backend.retrieval.match_policy import excerpt_from_text
from backend.retrieval.temporal_reconciler import format_date_br

_CITE_TAG_RE = re.compile(r"\[E(\d+)\]")
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
_ACT_NUMBER_RE = re.compile(r"(?<!/)\b\d+[.\d]*/\d{4}\b")

_SYNTHESIS_SYSTEM_PROMPT = """Você é o assistente do Ofício Claro para análise temporal de atos oficiais da Prefeitura de Bauru (DOM e portal oficial).

Instruções obrigatórias:
1. Responda exclusivamente em português (BR), com base SOMENTE nas evidências [E1]..[Ek] fornecidas abaixo.
2. As evidências já estão ordenadas do ato mais antigo para o mais recente. Em listas de servidores/equipes (temporal_roster) ou histórico de pessoa (person_history), siga a linha do tempo cronológica e destaque claramente:
   - Quem aparece ativo segundo os atos consultados (concurso/nomeação/posse sem desligamento posterior),
   - Quem foi exonerado, aposentado ou desligado em ato posterior,
   - Quem foi apenas aprovado/citado em edital sem posse localizada.
3. TODA afirmação factual (nome, cargo, data, matrícula, edição ou status) deve citar a(s) fonte(s) no formato [E1], [E2], etc.
4. Nunca invente nomes, datas, números de decreto/portaria/edição ou citações [En] fora do intervalo fornecido.
5. Se a cobertura tiver lacunas ou não confirmar algo, deixe explícito o que os documentos consultados mostram sem completar com suposições.
6. Use formatação limpa com tópicos curtos (sem tabelas complexas).
"""


def _groq_synthesis_enabled() -> bool:
    if os.getenv("OFICIO_CHAT_GROQ", "1").strip().lower() in ("0", "false", "no"):
        return False
    return bool(clean_groq_api_key())


def build_references(
    ordered_evidences: list[dict[str, Any]],
    *,
    query: str = "",
) -> list[dict[str, Any]]:
    """Monta o bloco references[] obrigatório com viewer_url, download_url e official_url."""
    refs: list[dict[str, Any]] = []
    for idx, ev in enumerate(ordered_evidences, start=1):
        ref_id = ev.get("evidence_id") or f"E{idx}"
        doc_id = ev.get("document_id")
        page_num = ev.get("page_number")
        raw_source = str(ev.get("source_url") or ev.get("pdf_url") or "").strip()
        official_base = raw_source.split("#")[0] if raw_source else None
        if not official_base and doc_id:
            official_base = official_source_url(str(doc_id))

        edition = ev.get("edition")
        edition_label = ev.get("edition_label")
        edition_display = ev.get("edition_display") or format_edition_display(
            edition, edition_label
        )
        pub_date = ev.get("publication_date_iso") or ev.get("publication_date")
        pub_display = ev.get("publication_date_display") or format_date_br(pub_date)

        act_type = (ev.get("act_type") or "").strip()
        act_num = (ev.get("act_number") or "").strip()
        title = (ev.get("title") or "").strip()
        if not title:
            if act_type and act_type != "pmb_hit" and act_num:
                title = f"{act_type} nº {act_num}"
            elif ev.get("lifecycle_label") and ev.get("lifecycle_label") != "Publicação":
                title = f"{ev['lifecycle_label']} — {edition_display}"
            else:
                title = f"Diário Oficial · {edition_display}"

        raw_text = str(ev.get("text") or ev.get("excerpt") or "").strip()
        snippet = excerpt_from_text(raw_text, query, limit=320) if query and raw_text else raw_text[:320]
        if len(raw_text) > 320 and not snippet.endswith("…") and not query:
            snippet = snippet.rstrip() + "…"

        provenance = ev.get("provenance") or (
            "pmb" if str(ev.get("extraction_method") or "").startswith("pmb") else "local"
        )
        badge = "Portal PMB" if provenance == "pmb" else "Índice DOM"
        mirrored = bool(doc_id and local_pdf_path(str(doc_id)))

        refs.append(
            {
                "ref_id": ref_id,
                "title": title,
                "document_id": doc_id,
                "edition": edition,
                "edition_label": edition_label,
                "edition_display": edition_display,
                "publication_date": pub_date,
                "publication_date_display": pub_display,
                "page_number": page_num,
                "lifecycle_kind": ev.get("lifecycle_kind"),
                "lifecycle_label": ev.get("lifecycle_label"),
                "snippet": snippet,
                "provenance": provenance,
                "source_badge": badge,
                "pdf_mirrored": mirrored,
                "official_url": official_base,
                "viewer_url": viewer_url(
                    document_id=str(doc_id) if doc_id else None,
                    source_url=official_base,
                    page_number=int(page_num) if page_num else None,
                ),
                "download_url": download_url(
                    document_id=str(doc_id) if doc_id else None,
                    source_url=official_base,
                ),
            }
        )
    return refs


def validate_synthesized_answer(
    answer: str,
    evidences: list[dict[str, Any]],
    *,
    question: str = "",
    coverage_warning: str = "",
) -> tuple[bool, str | None]:
    """Validador anti-alucinação: verifica citações [En], anos e números de ato."""
    text = (answer or "").strip()
    if len(text) < 20:
        return False, "answer_too_short"

    cites = [int(m) for m in _CITE_TAG_RE.findall(text)]
    if evidences:
        if not cites:
            return False, "missing_citations"
        max_idx = len(evidences)
        if any(idx < 1 or idx > max_idx for idx in cites):
            return False, "citation_out_of_range"
    elif cites:
        return False, "citation_without_evidences"

    grounded_parts = [question or "", coverage_warning or ""]
    for ev in evidences:
        grounded_parts.extend(
            [
                str(ev.get("text") or ""),
                str(ev.get("excerpt") or ""),
                str(ev.get("title") or ""),
                str(ev.get("document_id") or ""),
                str(ev.get("publication_date") or ""),
                str(ev.get("publication_date_iso") or ""),
                str(ev.get("publication_date_display") or ""),
                str(ev.get("act_number") or ""),
                str(ev.get("edition") or ""),
            ]
        )
    grounded_blob = " ".join(grounded_parts)

    for year_match in _YEAR_RE.finditer(text):
        yr = year_match.group(0)
        if yr not in grounded_blob:
            return False, f"ungrounded_year:{yr}"

    for act_match in _ACT_NUMBER_RE.finditer(text):
        num = act_match.group(0)
        if num not in grounded_blob:
            return False, f"ungrounded_act:{num}"

    return True, None


def _format_entity_trail(entity: dict[str, Any]) -> str:
    steps: list[str] = []
    for ev in entity.get("events") or []:
        date_txt = ev.get("date_display") or "sem data"
        label = ev.get("label") or ev.get("kind") or "ato"
        ref = ev.get("evidence_id") or "E?"
        steps.append(f"{label} em {date_txt} [{ref}]")
    mat_txt = ""
    mats = entity.get("matriculas") or []
    if mats:
        mat_txt = f" (matrícula {', '.join(mats)})"
    return f"- **{entity['name']}**{mat_txt}: " + " → ".join(steps)


def build_deterministic_chat_answer(
    plan: ChatPlan,
    reconciled: dict[str, Any],
) -> str:
    """Gera síntese temporal determinística e fiel às evidências [E1]..[Ek]."""
    ordered = reconciled.get("ordered_evidences") or []
    if not ordered:
        return (
            "Não localizei atos oficiais correspondentes nas edições indexadas nem no portal da PMB "
            "para essa consulta. Tente informar o nome completo da pessoa, a unidade/cargo sem abreviações "
            "ou o número do decreto/portaria/protocolo."
        )

    entities = reconciled.get("entities") or []
    active = reconciled.get("active_entities") or []
    exited = reconciled.get("exited_entities") or []
    transferred = reconciled.get("transferred_entities") or []
    pending = reconciled.get("pending_entities") or []

    lines: list[str] = []
    date_range = reconciled.get("date_range") or {}
    span = ""
    if date_range.get("from_display") and date_range.get("to_display"):
        span = f" (período de {date_range['from_display']} a {date_range['to_display']})"

    if entities and plan.intent in {"temporal_roster", "person_history", "followup"}:
        lines.append(
            f"Com base em {len(ordered)} ato(s) oficial(is) em ordem cronológica{span}:"
        )
        if active:
            lines.append("")
            lines.append(f"**Ativos segundo os atos consultados ({len(active)}):**")
            for ent in active[:25]:
                lines.append(_format_entity_trail(ent))
        if exited:
            lines.append("")
            lines.append(f"**Exonerados / aposentados / desligados ({len(exited)}):**")
            for ent in exited[:25]:
                lines.append(_format_entity_trail(ent))
        if transferred:
            lines.append("")
            lines.append(f"**Transferidos / removidos ({len(transferred)}):**")
            for ent in transferred[:25]:
                lines.append(_format_entity_trail(ent))
        if pending:
            lines.append("")
            lines.append(
                f"**Aprovados / citados em edital sem posse localizada ({len(pending)}):**"
            )
            for ent in pending[:25]:
                lines.append(_format_entity_trail(ent))

        other = [
            e
            for e in entities
            if e.get("status") == "mencionado_sem_status_conclusivo"
        ]
        if other:
            lines.append("")
            lines.append(f"**Outras menções identificadas ({len(other)}):**")
            for ent in other[:15]:
                lines.append(_format_entity_trail(ent))
    else:
        lines.append(
            f"Encontrei {len(ordered)} publicação(ões) oficial(is) relevante(s) em ordem cronológica{span}:"
        )

    lines.append("")
    lines.append("**Linha do tempo dos atos consultados:**")
    for ev in ordered[:18]:
        ref_id = ev.get("evidence_id") or "E?"
        d_txt = ev.get("publication_date_display") or "data não informada"
        ed_txt = ev.get("edition_display") or ""
        pg_txt = f"p. {ev['page_number']}" if ev.get("page_number") else ""
        meta_str = " · ".join(p for p in (d_txt, ed_txt, pg_txt) if p)
        lc_label = ev.get("lifecycle_label") or "Publicação"
        snip = excerpt_from_text(
            str(ev.get("text") or ev.get("excerpt") or ""),
            plan.resolved_query,
            limit=180,
        )
        lines.append(f"- **[{ref_id}]** ({meta_str}) — {lc_label}: {snip}")

    return "\n".join(lines).strip()


def _format_evidences_for_llm(ordered: list[dict[str, Any]], *, query: str) -> str:
    blocks: list[str] = []
    budget = 14000
    for ev in ordered[:30]:
        ref_id = ev.get("evidence_id") or "E?"
        d_txt = ev.get("publication_date_display") or "data não informada"
        ed_txt = ev.get("edition_display") or ""
        pg_txt = f"p. {ev['page_number']}" if ev.get("page_number") else ""
        lc_label = ev.get("lifecycle_label") or "Publicação"
        raw = str(ev.get("text") or ev.get("excerpt") or "").strip()
        text_slice = excerpt_from_text(raw, query, limit=650) if len(raw) > 650 else raw
        block = f"[{ref_id}] {d_txt} | {ed_txt} | {pg_txt} | Tipo: {lc_label}\n{text_slice}"
        if len(block) > budget and blocks:
            break
        blocks.append(block)
        budget -= len(block)
    return "\n\n".join(blocks)


def _format_reconciliation_hint(reconciled: dict[str, Any]) -> str:
    lines: list[str] = []
    for label, key in (
        ("Ativos segundo DOM", "active_entities"),
        ("Exonerados/desligados", "exited_entities"),
        ("Transferidos/removidos", "transferred_entities"),
        ("Aprovados sem posse localizada", "pending_entities"),
    ):
        items = reconciled.get(key) or []
        if items:
            summary = "; ".join(
                f"{e['name']} ({' -> '.join(ev['evidence_id'] for ev in e['events'])})"
                for e in items[:20]
            )
            lines.append(f"{label}: {summary}")
    return "\n".join(lines)


def _synthesize_with_groq(
    question: str,
    plan: ChatPlan,
    reconciled: dict[str, Any],
    *,
    history: list[dict[str, str]] | None = None,
) -> tuple[str | None, str | None]:
    ordered = reconciled.get("ordered_evidences") or []
    if not ordered or not _groq_synthesis_enabled():
        return None, "disabled_or_no_key"

    evidences_block = _format_evidences_for_llm(ordered, query=plan.resolved_query)
    reconcile_hint = _format_reconciliation_hint(reconciled)
    coverage_warning = reconciled.get("coverage_warning") or ""

    messages: list[dict[str, str]] = [
        {"role": "system", "content": _SYNTHESIS_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Intenção detectada: {plan.intent}\n"
                f"Cobertura: {coverage_warning}\n\n"
                + (
                    f"Pré-reconciliação cronológica:\n{reconcile_hint}\n\n"
                    if reconcile_hint
                    else ""
                )
                + f"Evidências cronológicas (antigo -> recente):\n\n{evidences_block}"
            ),
        },
        {
            "role": "assistant",
            "content": "Entendido. Vou sintetizar em ordem cronológica usando apenas essas evidências e citando [E1]..[Ek].",
        },
    ]

    for turn in (history or [])[-4:]:
        role = (turn.get("role") or "").strip().lower()
        content = (turn.get("content") or "").strip()[:300]
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": question.strip()})

    text, err = groq_chat_completion(
        messages=messages,
        temperature=0.15,
        max_tokens=700,
        timeout=18.0,
    )
    if err or not text:
        return None, err or "empty_response"

    ok, val_err = validate_synthesized_answer(
        text,
        ordered,
        question=question,
        coverage_warning=coverage_warning,
    )
    if not ok:
        return None, f"validation:{val_err}"
    return text.strip(), None


def synthesize_chat_response(
    question: str,
    plan: ChatPlan,
    retrieval_result: dict[str, Any],
    *,
    history: list[dict[str, str]] | None = None,
    use_llm: bool | None = None,
) -> dict[str, Any]:
    """Produz resposta final estruturada do chatbot com referências e cobertura temporal."""
    if plan.blocked:
        return {
            "status": "blocked",
            "intent": "guard",
            "answer": plan.guard_answer,
            "refusal_reason": plan.refusal_reason,
            "clarification_prompt": plan.guard_clarification,
            "coverage_warning": (
                "Consulta fora do escopo do Diário Oficial e atos administrativos da Prefeitura de Bauru."
            ),
            "references": [],
            "timeline": [],
            "reconciliation": {
                "active_count": 0,
                "exited_count": 0,
                "transferred_count": 0,
                "pending_count": 0,
                "active": [],
                "exited": [],
                "transferred": [],
                "pending": [],
            },
            "sources_used": [],
            "pmb_live_status": "skipped",
            "planner_mode": plan.planner_mode,
            "synthesizer_mode": "guard",
            "fallback_reason": None,
            "query_original": plan.original_query,
            "query_resolved": plan.resolved_query,
            "acronyms_expanded": plan.acronym_expansions,
            "sub_queries": [],
            "duration_ms": retrieval_result.get("duration_ms", 0),
            "stages": retrieval_result.get("stages") or [],
        }

    reconciled = retrieval_result.get("reconciled") or {}
    ordered = list(reconciled.get("ordered_evidences") or [])
    coverage_warning = str(reconciled.get("coverage_warning") or "")
    references = build_references(ordered, query=plan.resolved_query)

    answer: str | None = None
    synthesizer_mode = "deterministic"
    fallback_reason: str | None = None

    if ordered and use_llm is not False and _groq_synthesis_enabled():
        answer, err = _synthesize_with_groq(
            question,
            plan,
            reconciled,
            history=history,
        )
        if answer:
            synthesizer_mode = "groq"
        else:
            fallback_reason = err or "groq_unavailable"
    elif ordered and use_llm is False:
        fallback_reason = "llm_disabled"
    elif ordered:
        fallback_reason = "disabled_or_no_key"

    if not answer:
        answer = build_deterministic_chat_answer(plan, reconciled)

    active = reconciled.get("active_entities") or []
    exited = reconciled.get("exited_entities") or []
    transferred = reconciled.get("transferred_entities") or []
    pending = reconciled.get("pending_entities") or []

    def _compact_ent(e: dict[str, Any]) -> dict[str, Any]:
        return {
            "name": e.get("name"),
            "status": e.get("status"),
            "status_label": e.get("status_label"),
            "matriculas": e.get("matriculas") or [],
            "events": e.get("events") or [],
        }

    timeline = [
        {
            "ref_id": ref["ref_id"],
            "date": ref["publication_date"],
            "date_display": ref["publication_date_display"],
            "edition_display": ref["edition_display"],
            "page_number": ref["page_number"],
            "lifecycle_kind": ref["lifecycle_kind"],
            "lifecycle_label": ref["lifecycle_label"],
            "title": ref["title"],
        }
        for ref in references
    ]

    status = "ok" if ordered else "not_found"

    return {
        "status": status,
        "intent": plan.intent,
        "answer": answer,
        "refusal_reason": None if ordered else "no_evidence",
        "clarification_prompt": None,
        "coverage_warning": coverage_warning,
        "references": references,
        "timeline": timeline,
        "reconciliation": {
            "active_count": len(active),
            "exited_count": len(exited),
            "transferred_count": len(transferred),
            "pending_count": len(pending),
            "active": [_compact_ent(e) for e in active],
            "exited": [_compact_ent(e) for e in exited],
            "transferred": [_compact_ent(e) for e in transferred],
            "pending": [_compact_ent(e) for e in pending],
        },
        "sources_used": list(retrieval_result.get("sources_used") or []),
        "pmb_live_status": retrieval_result.get("pmb_live_status") or "disabled",
        "planner_mode": plan.planner_mode,
        "synthesizer_mode": synthesizer_mode,
        "fallback_reason": fallback_reason,
        "query_original": plan.original_query,
        "query_resolved": plan.resolved_query,
        "acronyms_expanded": plan.acronym_expansions,
        "sub_queries": [sq.query for sq in plan.sub_queries],
        "duration_ms": int(retrieval_result.get("duration_ms") or 0),
        "stages": list(retrieval_result.get("stages") or []),
    }
