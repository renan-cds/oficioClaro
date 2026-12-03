"""Rota de consulta do Ofício Claro."""

from __future__ import annotations

import os
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.generation.ai_orchestrator import generate_search_response
from backend.generation.llm import ollama_available

router = APIRouter(prefix="/api", tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Pergunta em linguagem natural")
    limit: int = Field(8, ge=1, le=20)
    use_llm: bool = Field(
        True,
        description="Usa Ollama local quando disponível (OFICIO_CLARO_AUTO_LLM=1).",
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
    auto_llm = os.getenv("OFICIO_CLARO_AUTO_LLM", "1") == "1"
    force_llm = body.use_llm or auto_llm
    validated = generate_search_response(
        body.query,
        limit=body.limit,
        force_llm=force_llm,
        municipality=body.municipality,
        edition=body.edition,
        year=body.year,
    )
    return SearchResponse(
        status=validated.get("status", "error"),
        answer=validated.get("answer", ""),
        acts=validated.get("acts", []),
        confidence=validated.get("confidence", "none"),
        refusal_reason=validated.get("refusal_reason"),
        scope_note=validated.get("scope_note"),
        clarification_prompt=validated.get("clarification_prompt"),
        evidences_preview=validated.get("evidences_preview"),
        mode=validated.get("mode", "deterministic"),
    )
