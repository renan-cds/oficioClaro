"""Rota de consulta do Ofício Claro."""

from __future__ import annotations

import os
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.generation.ai_orchestrator import generate_search_response
from backend.generation.llm import ollama_available
from backend.generation.result_cards import act_to_result_card

router = APIRouter(prefix="/api", tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Pergunta em linguagem natural")
    limit: int = Field(8, ge=1, le=50)
    use_llm: bool | None = Field(
        None,
        description="Se omitido, segue OFICIO_CLARO_AUTO_LLM (padrão desligado na API).",
    )
    fast: bool = Field(
        True,
        description="True = só FTS5 (resposta rápida). False = híbrido com vetores.",
    )
    municipality: str | None = "Bauru"
    edition: int | None = None
    year: str | None = None


class SearchResponse(BaseModel):
    status: Literal["found", "ambiguous", "not_found", "needs_clarification", "error"]
    answer: str
    acts: list[dict[str, Any]]
    confidence: str
    refusal_reason: str | None = None
    scope_note: str | None = None
    clarification_prompt: str | None = None
    evidences_preview: list[dict[str, Any]] | None = None
    mode: str = "deterministic"
    result_cards: list[dict[str, Any]] = Field(default_factory=list)
    corpus_scope: str = "do_diario_oficial"
    sources_used: list[str] = Field(default_factory=list)
    match_policy: str | None = None
    query_kind: str | None = None
    pmb_raw_count: int = 0
    pmb_after_filter: int = 0
    local_hit_count: int = 0
    duration_ms: int | None = None


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "oficio-claro",
        "ollama": ollama_available(),
        "cost": "R$ 0,00",
    }


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest) -> SearchResponse:
    auto_llm = os.getenv("OFICIO_CLARO_AUTO_LLM", "0") == "1"
    if body.use_llm is None:
        force_llm = auto_llm
    else:
        force_llm = body.use_llm
    validated = generate_search_response(
        body.query,
        limit=body.limit,
        force_llm=force_llm,
        fast_search=body.fast,
        municipality=body.municipality,
        edition=body.edition,
        year=body.year,
    )
    acts = validated.get("acts", [])
    cards = [act_to_result_card(act) for act in acts[: body.limit]]
    return SearchResponse(
        status=validated.get("status", "error"),
        answer=validated.get("answer", ""),
        acts=acts,
        confidence=validated.get("confidence", "none"),
        refusal_reason=validated.get("refusal_reason"),
        scope_note=validated.get("scope_note"),
        clarification_prompt=validated.get("clarification_prompt"),
        evidences_preview=validated.get("evidences_preview"),
        mode=validated.get("mode", "deterministic"),
        result_cards=cards,
        sources_used=list(validated.get("sources_used") or []),
        match_policy=validated.get("match_policy"),
        query_kind=validated.get("query_kind"),
        pmb_raw_count=int(validated.get("pmb_raw_count") or 0),
        pmb_after_filter=int(validated.get("pmb_after_filter") or 0),
        local_hit_count=int(validated.get("local_hit_count") or 0),
        duration_ms=validated.get("duration_ms"),
    )
