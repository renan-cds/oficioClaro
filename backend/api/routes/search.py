"""Rota de consulta do Ofício Claro."""

from __future__ import annotations

import json
import os
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.api.rate_limit import enforce_rate_limit
from backend.generation.ai_orchestrator import generate_search_response
from backend.generation.llm import ollama_status
from backend.generation.result_cards import (
    act_to_result_card,
    dedupe_republished_acts,
    sort_acts_newest_first,
)
from backend.indexing.scope import build_scope_note
from backend.retrieval.locate import build_locate_response
from backend.retrieval.person_timeline import build_person_timeline
from backend.retrieval.query_cache import (
    cache_get,
    cache_set,
    search_cache_key,
)
from backend.retrieval.query_guard import assess_query_guard
from backend.retrieval.query_router import QueryKind, classify

router = APIRouter(prefix="/api", tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Pergunta em linguagem natural (até 200 caracteres)",
    )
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
    stages: list[dict[str, Any]] = Field(default_factory=list)
    enriched_count: int = 0
    query_original: str | None = None
    query_resolved: str | None = None
    rewrite_method: str | None = None


@router.get("/person")
def person_timeline(
    request: Request,
    q: str = "",
    limit: int = 50,
    municipality: str | None = "Bauru",
) -> dict[str, Any]:
    """Timeline cronológica de menções a um nome (B8)."""
    enforce_rate_limit(request, "search")
    query = (q or "").strip()[:200]
    if not query:
        return {"status": "error", "answer": "Parâmetro q obrigatório.", "acts": []}
    guard = assess_query_guard(query)
    if guard.blocked:
        return {
            "status": guard.status,
            "answer": guard.answer,
            "acts": [],
            "refusal_reason": guard.refusal_reason,
            "result_cards": [],
        }
    limit = max(1, min(limit, 80))
    payload = build_person_timeline(
        query, limit=limit, municipality=municipality
    )
    acts = sort_acts_newest_first((payload.get("acts") or [])[:limit])
    cards = [act_to_result_card(act) for act in acts]
    return {**payload, "acts": acts, "result_cards": cards}


@router.api_route("/health", methods=["GET", "HEAD"])
def health() -> dict[str, Any]:
    ollama = ollama_status()
    return {
        "status": "ok",
        "service": "oficio-claro",
        "ollama": ollama["available"],
        "ollama_detail": ollama,
        "groq_rewrite": bool((os.getenv("GROQ_API_KEY") or "").strip())
        and os.getenv("OFICIO_GROQ_REWRITE", "1").strip().lower()
        not in ("0", "false", "no"),
        "cost": "R$ 0,00",
    }


def _guard_response(query: str, *, on_stage=None) -> SearchResponse | None:
    """Recusa imediata (sem retrieve/PMB) para prompts fora de contexto."""
    guard = assess_query_guard(query)
    if not guard.blocked:
        return None
    if on_stage:
        on_stage("guard", {"reason": guard.refusal_reason})
    return SearchResponse(
        status=guard.status,  # type: ignore[arg-type]
        answer=guard.answer,
        acts=[],
        confidence="none",
        refusal_reason=guard.refusal_reason,
        scope_note=build_scope_note(),
        clarification_prompt=guard.clarification_prompt,
        mode="deterministic",
        result_cards=[],
        query_kind="guard",
        query_original=query,
        query_resolved=query,
        rewrite_method="identity",
        stages=[
            {
                "stage": "guard",
                "t_ms": 0,
                "detail": {"reason": guard.refusal_reason},
            }
        ],
    )


def _run_search(body: SearchRequest, *, on_stage=None) -> SearchResponse:
    blocked = _guard_response(body.query, on_stage=on_stage)
    if blocked is not None:
        return blocked

    auto_llm = os.getenv("OFICIO_CLARO_AUTO_LLM", "0") == "1"
    if body.use_llm is None:
        force_llm = auto_llm
    else:
        force_llm = body.use_llm
    cache_key = search_cache_key(
        body.query,
        limit=body.limit,
        fast=body.fast,
        municipality=body.municipality,
        edition=body.edition,
        year=body.year,
    )
    # Cache só em busca síncrona sem stream (on_stage=None).
    if on_stage is None:
        cached = cache_get(cache_key)
        if isinstance(cached, dict):
            return SearchResponse(**cached)

    validated = generate_search_response(
        body.query,
        limit=body.limit,
        force_llm=force_llm,
        fast_search=body.fast,
        municipality=body.municipality,
        edition=body.edition,
        year=body.year,
        on_stage=on_stage,
    )
    raw_acts = sort_acts_newest_first(validated.get("acts", []))
    acts = dedupe_republished_acts(raw_acts)[: body.limit]
    cards = [act_to_result_card(act) for act in acts]
    answer_text = validated.get("answer", "")
    if (
        validated.get("status") == "ambiguous"
        and acts
        and "O mais alinhado à pergunta está na" in answer_text
    ):
        n_acts = len(acts)
        head = (
            "Encontrei 1 publicação oficial."
            if n_acts == 1
            else f"Encontrei {n_acts} publicações oficiais (da mais recente para a mais antiga)."
        )
        answer_text = (
            f"{head} Clique em Resumo para entender o contexto ou perguntar à IA sobre o PDF."
        )
    response = SearchResponse(
        status=validated.get("status", "error"),
        answer=answer_text,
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
        stages=list(validated.get("stages") or []),
        enriched_count=int(validated.get("enriched_count") or 0),
        query_original=validated.get("query_original"),
        query_resolved=validated.get("query_resolved"),
        rewrite_method=validated.get("rewrite_method"),
    )
    if on_stage is None and response.status in {"found", "ambiguous", "not_found"}:
        cache_set(cache_key, response.model_dump())
    return response


@router.post("/search", response_model=SearchResponse)
def search(request: Request, body: SearchRequest) -> SearchResponse:
    enforce_rate_limit(request, "search")
    return _run_search(body)


@router.post("/query")
def query_unified(request: Request, body: SearchRequest) -> dict[str, Any]:
    """Rota única: protocolo → locate; resto → search."""
    enforce_rate_limit(request, "search")
    blocked = _guard_response(body.query)
    if blocked is not None:
        return blocked.model_dump()
    plan = classify(body.query)
    if plan.kind == QueryKind.PROTOCOL:
        payload = build_locate_response(
            body.query, limit=max(body.limit, 20), municipality=body.municipality
        )
        acts = sort_acts_newest_first(payload.get("acts", [])[: body.limit])
        cards = [act_to_result_card(act) for act in acts]
        return {
            **payload,
            "acts": acts,
            "result_cards": cards,
            "hit_count": len(acts),
            "query_kind": plan.kind.value,
        }
    return _run_search(body).model_dump()


@router.post("/search/stream")
def search_stream(request: Request, body: SearchRequest) -> StreamingResponse:
    enforce_rate_limit(request, "search")
    """
    SSE com progresso real: emite `stage` conforme o retrieve avança
    (callback sincronizado via fila) e `result` ao final.
    """
    import queue
    import threading

    def event_gen():
        q: queue.Queue[dict[str, Any] | None] = queue.Queue()

        def on_stage(name: str, detail: dict[str, Any] | None) -> None:
            q.put({"event": "stage", "stage": name, "detail": detail or {}})

        holder: dict[str, Any] = {}

        def worker() -> None:
            try:
                holder["result"] = _run_search(body, on_stage=on_stage)
            except Exception as exc:  # noqa: BLE001
                holder["error"] = str(exc)
            finally:
                q.put(None)

        threading.Thread(target=worker, daemon=True).start()
        while True:
            item = q.get()
            if item is None:
                break
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        if holder.get("error"):
            yield f"data: {json.dumps({'event': 'error', 'message': holder['error']}, ensure_ascii=False)}\n\n"
            return
        result: SearchResponse = holder["result"]
        yield f"data: {json.dumps({'event': 'result', 'payload': result.model_dump()}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
