"""Localizador — listagem determinística por número/protocolo."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from backend.api.rate_limit import enforce_rate_limit
from backend.generation.result_cards import (
    act_to_result_card,
    sort_acts_newest_first,
)
from backend.retrieval.locate import build_locate_response
from backend.retrieval.query_guard import assess_query_guard

router = APIRouter(prefix="/api", tags=["locate"])


class LocateRequest(BaseModel):
    q: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Número de protocolo, ato ou termo exato",
    )
    limit: int = Field(30, ge=1, le=80)
    municipality: str | None = "Bauru"


class LocateResponse(BaseModel):
    status: Literal["found", "ambiguous", "not_found"]
    answer: str
    acts: list[dict[str, Any]]
    confidence: str
    refusal_reason: str | None = None
    scope_note: str | None = None
    clarification_prompt: str | None = None
    mode: str = "locator"
    result_cards: list[dict[str, Any]] = Field(default_factory=list)
    hit_count: int = 0
    pmb_hit_count: int = 0
    local_hit_count: int = 0
    sources_used: list[str] = Field(default_factory=list)
    match_policy: str | None = None


@router.get("/locate", response_model=LocateResponse)
def locate_get(
    request: Request,
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(30, ge=1, le=80),
    municipality: str | None = Query("Bauru"),
) -> LocateResponse:
    enforce_rate_limit(request, "locate")
    return _locate(q, limit=limit, municipality=municipality)


@router.post("/locate", response_model=LocateResponse)
def locate_post(request: Request, body: LocateRequest) -> LocateResponse:
    enforce_rate_limit(request, "locate")
    return _locate(body.q, limit=body.limit, municipality=body.municipality)


def _locate(
    q: str,
    *,
    limit: int,
    municipality: str | None,
) -> LocateResponse:
    guard = assess_query_guard(q)
    if guard.blocked:
        return LocateResponse(
            status="not_found",
            answer=guard.answer,
            acts=[],
            confidence="none",
            refusal_reason=guard.refusal_reason,
            clarification_prompt=guard.clarification_prompt,
            mode="locator",
            result_cards=[],
            hit_count=0,
        )
    payload = build_locate_response(q, limit=limit, municipality=municipality)
    acts = sort_acts_newest_first(payload.get("acts", [])[:limit])
    cards = [act_to_result_card(act) for act in acts]
    return LocateResponse(
        status=payload.get("status", "not_found"),
        answer=payload.get("answer", ""),
        acts=acts,
        confidence=payload.get("confidence", "none"),
        refusal_reason=payload.get("refusal_reason"),
        scope_note=payload.get("scope_note"),
        clarification_prompt=payload.get("clarification_prompt"),
        mode=payload.get("mode", "locator"),
        result_cards=cards,
        hit_count=len(acts),
        pmb_hit_count=int(payload.get("pmb_hit_count") or 0),
        local_hit_count=int(payload.get("local_hit_count") or 0),
        sources_used=list(payload.get("sources_used") or []),
        match_policy=payload.get("match_policy"),
    )