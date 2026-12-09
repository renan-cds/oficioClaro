"""Orquestração IA: retrieval unificado + LLM local + validação."""

from __future__ import annotations

import json
import os
import re
from typing import Any

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
_NUMBER_ACT_RE = re.compile(r"\d+[.\d]*/\d{4}")


def _polish_is_safe(draft: dict[str, Any], polished: str) -> bool:
    """Rejeita reescrita que introduz anos ou números de ato novos."""
    base_answer = (draft.get("answer") or "").strip()
    polished = polished.strip()
    if not polished or len(polished) > max(420, len(base_answer) * 2):
        return False
    if re.search(r"^\s*\d+\.", polished, re.MULTILINE):
        return False
    blob = base_answer + " ".join(
        f"{a.get('act_number') or ''} {a.get('publication_date') or ''}"
        for a in (draft.get("acts") or [])
    )
    for match in _YEAR_RE.finditer(polished):
        if match.group(0) not in blob:
            return False
    for match in _NUMBER_ACT_RE.finditer(polished):
        if match.group(0) not in blob:
            return False
    return True


from backend.generation.deterministic import build_deterministic_response
from backend.generation.llm import (
    LLMUnavailableError,
    generate_with_ollama,
    llm_mode,
    llm_structured_response_sane,
    ollama_available,
    polish_answer_with_ollama,
)
from backend.generation.response_validator import validate_response
from backend.retrieval.retrieve import retrieve


def generate_search_response(
    question: str,
    *,
    limit: int = 10,
    force_llm: bool | None = None,
    fast_search: bool = False,
    on_stage: Any = None,
    **filters: Any,
) -> dict[str, Any]:
    bag = retrieve(
        question,
        limit=limit,
        fast_search=fast_search,
        municipality=filters.get("municipality", "Bauru"),
        edition=filters.get("edition"),
        year=filters.get("year"),
        on_stage=on_stage,
    )
    evidences = bag["evidences"]
    resolved_q = (bag.get("query_resolved") or question).strip()
    pmb_mode = "pmb_portal" in bag.get("sources_used", [])
    # Recuperação é sempre determinística; Ollama só polishes/reescreve texto.
    # Na Fly: AUTO_LLM=0 (2GB + auto-stop). Em PC/VPS ≥16GB: AUTO_LLM=1 + LLM_MODE=polish.
    use_llm = force_llm
    if use_llm is None:
        use_llm = llm_mode() != "off"
    mode_pref = llm_mode() if force_llm is not False else "off"
    if force_llm is True and mode_pref == "off":
        mode_pref = "polish"

    # Matching/excerpt usam a query já limpa (chat → termos).
    base = build_deterministic_response(resolved_q, evidences)
    # Recusas semânticas (vaga / município / interno) olham a frase original do usuário.
    if not (base.get("acts") or []):
        orig_gate = build_deterministic_response(question, [])
        if orig_gate.get("refusal_reason") in {
            "vague_query",
            "wrong_municipality",
            "out_of_scope_internal",
            "out_of_scope_topic",
            "malicious_prompt",
        }:
            base = orig_gate
    mode = "deterministic"
    raw = base

    if use_llm and mode_pref != "off" and ollama_available():
        try:
            if mode_pref == "full":
                structured = generate_with_ollama(question, evidences)
                if llm_structured_response_sane(structured):
                    trial = validate_response(structured)
                    has_acts = bool(trial.get("acts"))
                    st = trial.get("status")
                    if st in {"found", "ambiguous"} and has_acts:
                        raw = structured
                        mode = "ollama"
                    elif st in {
                        "not_found",
                        "needs_clarification",
                        "error",
                    } and not (
                        base.get("status") in {"found", "ambiguous"}
                        and base.get("acts")
                    ):
                        raw = structured
                        mode = "ollama"
            if mode == "deterministic":
                polished = polish_answer_with_ollama(question, base)
                if polished and _polish_is_safe(base, polished):
                    raw = {**base, "answer": polished}
                    mode = "ollama"
        except (LLMUnavailableError, json.JSONDecodeError, KeyError, TypeError):
            pass
        except Exception:  # noqa: BLE001
            pass

    validated = validate_response(raw)
    validated["sources_used"] = bag.get("sources_used", [])
    validated["match_policy"] = bag.get("match_policy")
    validated["query_kind"] = bag.get("kind")
    validated["pmb_raw_count"] = bag.get("pmb_raw_count", 0)
    validated["pmb_after_filter"] = bag.get("pmb_after_filter", 0)
    validated["local_hit_count"] = bag.get("local_hit_count", 0)
    validated["duration_ms"] = bag.get("duration_ms")
    validated["stages"] = bag.get("stages") or []
    validated["enriched_count"] = bag.get("enriched_count") or 0
    validated["query_original"] = bag.get("query_original") or question
    validated["query_resolved"] = resolved_q
    validated["rewrite_method"] = bag.get("rewrite_method") or "identity"

    # Recusas semânticas do determinístico sempre vencem (F5: ofício interno).
    # Em CI o portal PMB costuma estar indisponível e senão virava pmb_unavailable.
    semantic_refusal = base.get("refusal_reason")
    if semantic_refusal in {
        "out_of_scope_internal",
        "wrong_municipality",
        "vague_query",
        "out_of_scope_topic",
        "malicious_prompt",
    }:
        validated["mode"] = "deterministic"
        validated["status"] = base.get("status") or "not_found"
        validated["refusal_reason"] = semantic_refusal
        validated["acts"] = []
        validated["confidence"] = "none"
        if base.get("answer"):
            validated["answer"] = base["answer"]
        if base.get("clarification_prompt") is not None:
            validated["clarification_prompt"] = base.get("clarification_prompt")
    elif bag.get("refusal_reason") == "pmb_no_distinctive_match":
        validated["mode"] = "search_pmb"
        validated["status"] = "not_found"
        validated["acts"] = []
        validated["confidence"] = "none"
        validated["refusal_reason"] = "pmb_no_distinctive_match"
        # Fallback se a busca lexical não fechou termos — mensagem amigável,
        # sem jargão técnico de “identificadores/homônimos”.
        validated["answer"] = (
            "Não encontrei um documento oficial que combine com essa busca. "
            "Se o pedido for um ato publicado em Bauru, informe nome de pessoa, "
            "tipo de ato ou número. Se o contexto for outro (pedido geral, "
            "receita, conversa), o Ofício Claro não atende esse tipo de pergunta."
        )
    elif pmb_mode and mode == "deterministic":
        # Espelho local / extracted: manter texto determinístico (não fingir
        # que a listagem curta do portal devolveu os atos).
        used_local_mirror = "local_extracted" in bag.get("sources_used", []) or (
            "local_enrich" in bag.get("sources_used", [])
        )
        n = len(validated.get("acts") or [])
        if used_local_mirror and n:
            validated["mode"] = "search_pmb"
            validated["status"] = "ambiguous" if n > 1 else "found"
            validated["answer"] = ""
        elif n:
            validated["mode"] = "search_pmb"
            # Contagem fica no frontend; evitar texto “portal/listagem”.
            validated["answer"] = ""
            validated["status"] = "ambiguous" if n > 1 else "found"
        else:
            validated["mode"] = "search_pmb"
            validated["status"] = "not_found"
            validated["refusal_reason"] = (
                bag.get("refusal_reason") or "no_evidence"
            )
    elif bag.get("refusal_reason") == "pmb_unavailable" and not evidences:
        validated["refusal_reason"] = "pmb_unavailable"
        validated["mode"] = mode
    else:
        validated["mode"] = mode

    validated["evidences_preview"] = [
        {
            "chunk_id": item.get("chunk_id"),
            "document_id": item.get("document_id"),
            "edition": item.get("edition"),
            "edition_label": item.get("edition_label"),
            "page_number": item.get("page_number"),
            "score": item.get("score"),
            "provenance": item.get("provenance"),
        }
        for item in evidences[:20]
    ]
    return validated
