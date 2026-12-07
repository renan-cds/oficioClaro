"""Orquestração IA: retrieval + LLM local + validação (sem inventar fatos)."""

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
from backend.retrieval.query_parse import effective_search_limit, parse_query_filters
from backend.generation.llm import (
    LLMUnavailableError,
    generate_with_ollama,
    llm_structured_response_sane,
    ollama_available,
    polish_answer_with_ollama,
)
from backend.generation.response_validator import validate_response
from backend.ingestion.pmb_search import pmb_hits_as_evidences, search_pmb_portal
from backend.retrieval.hybrid_search import search_hybrid
from backend.retrieval.locate import locate_as_evidences
from backend.retrieval.pmb_augment import rank_pmb_hits, should_query_pmb_portal


def generate_search_response(
    question: str,
    *,
    limit: int = 10,
    force_llm: bool | None = None,
    fast_search: bool = False,
    **filters: Any,
) -> dict[str, Any]:
    parsed = parse_query_filters(question, filters)
    search_limit = effective_search_limit(
        limit, is_protocol_number=bool(parsed.get("is_protocol_number"))
    )
    search_filters = {
        k: parsed[k]
        for k in ("municipality", "edition", "year")
        if parsed.get(k) is not None
    }
    proto = bool(parsed.get("is_protocol_number"))
    if proto:
        evidences = locate_as_evidences(
            parsed["query"],
            limit=search_limit,
            municipality=search_filters.get("municipality"),
        )
    else:
        evidences = search_hybrid(
            parsed["query"],
            limit=search_limit,
            fast_search=fast_search,
            relax_score_gap=False,
            **search_filters,
        )

    pmb_mode = False
    if should_query_pmb_portal(
        question, evidences, is_protocol_number=proto
    ):
        pmb_payload = search_pmb_portal(question.strip())
        if pmb_payload.get("status") == "ok" and pmb_payload.get("hits"):
            ranked = rank_pmb_hits(question.strip(), pmb_payload["hits"])
            if ranked:
                pmb_cap = min(50, max(search_limit, limit, 20))
                pmb_ev = pmb_hits_as_evidences(
                    ranked,
                    limit=pmb_cap,
                    municipality=search_filters.get("municipality") or "Bauru",
                )
                if pmb_ev:
                    evidences = pmb_ev
                    pmb_mode = True
            else:
                # Portal listou itens, mas nenhum trecho contém os termos distintivos.
                evidences = []
                pmb_mode = True
    use_llm = force_llm
    if use_llm is None:
        use_llm = os.getenv("OFICIO_CLARO_AUTO_LLM", "1") == "1"

    base = build_deterministic_response(question, evidences)
    mode = "deterministic"
    raw = base

    if use_llm and ollama_available():
        try:
            structured = generate_with_ollama(question, evidences)
            if llm_structured_response_sane(structured):
                trial = validate_response(structured)
                has_acts = bool(trial.get("acts"))
                st = trial.get("status")
                if st in {"found", "ambiguous"} and has_acts:
                    raw = structured
                    mode = "ollama"
                elif st in {"not_found", "needs_clarification", "error"} and not (
                    base.get("status") in {"found", "ambiguous"} and base.get("acts")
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
    if pmb_mode and mode == "deterministic":
        validated["mode"] = "search_pmb"
        n = len(validated.get("acts") or [])
        validated["answer"] = (
            f"O portal oficial da PMB retornou {n} resultado{'s' if n != 1 else ''} "
            f"para “{question.strip()}” (listagem do site). "
            "Links abrem o PDF oficial da prefeitura."
        )
        if n > 1:
            validated["status"] = "ambiguous"
        elif n == 1:
            validated["status"] = "found"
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
        }
        for item in evidences[:5]
    ]
    return validated