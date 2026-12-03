"""Rota de consulta do Ofício Claro."""

from __future__ import annotations

import os
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.generation.deterministic import build_deterministic_response
from backend.generation.llm import LLMUnavailableError, generate_with_ollama, ollama_available
from backend.generation.response_validator import validate_response
from backend.retrieval.hybrid_search import search_hybrid

router = APIRouter(prefix="/api", tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Pergunta em linguagem natural")
    limit: int = Field(8, ge=1, le=20)
    use_llm: bool = Field(
        False,
        description="Se true e Ollama estiver disponível, tenta geração local.",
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
    evidences = search_hybrid(
        body.query,
        limit=body.limit,
        municipality=body.municipality,
        edition=body.edition,
        year=body.year,
    )

    auto_llm = os.getenv("OFICIO_CLARO_AUTO_LLM", "1") == "1"
    mode = "deterministic"
    if ollama_available() and (body.use_llm or auto_llm):
        try:
            raw = generate_with_ollama(body.query, evidences)
            mode = "ollama"
        except LLMUnavailableError:
            raw = build_deterministic_response(body.query, evidences)
    else:
        raw = build_deterministic_response(body.query, evidences)

    validated = validate_response(raw)
    preview = [
        {
            "chunk_id": item.get("chunk_id"),
            "document_id": item.get("document_id"),
            "edition": item.get("edition"),
            "page_number": item.get("page_number"),
            "act_type": item.get("act_type"),
            "act_number": item.get("act_number"),
            "pdf_url": item.get("pdf_url"),
            "score": item.get("score"),
        }
        for item in evidences[:5]
    ]
    return SearchResponse(
        status=validated.get("status", "error"),
        answer=validated.get("answer", ""),
        acts=validated.get("acts", []),
        confidence=validated.get("confidence", "none"),
        refusal_reason=validated.get("refusal_reason"),
        scope_note=validated.get("scope_note"),
        clarification_prompt=validated.get("clarification_prompt"),
        evidences_preview=preview,
        mode=mode,
    )
