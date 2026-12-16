"""Rotas conversacionais v2 (/api/chat, /api/chat/stream, /api/config)."""

from __future__ import annotations

import json
import os
import queue
import threading
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.api.rate_limit import enforce_rate_limit
from backend.generation.chat_synthesizer import synthesize_chat_response
from backend.retrieval.chat_planner import execute_chat_retrieval, plan_chat_query
from backend.retrieval.pmb_augment import pmb_search_enabled

router = APIRouter(prefix="/api", tags=["chat"])

_STAGE_LABELS: dict[str, str] = {
    "guard": "Verificando escopo da pergunta",
    "plan": "Interpretando pergunta e expandindo siglas",
    "wave1_retrieval": "Consultando base local e portal oficial da PMB",
    "wave1_done": "Primeira onda concluída",
    "wave2_entity_hopping": "Cruzando histórico de atos e matrículas",
    "wave2_done": "Cruzamento de atos concluído",
    "reconcile_timeline": "Ordenando cronologicamente e reconciliando status",
    "synthesize": "Redigindo resposta com citações e PDFs",
    "done": "Concluído",
}


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=1200)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=400)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    year: str | None = Field(default=None, max_length=4)
    municipality: str | None = "Bauru"
    use_pmb_live: bool | None = None
    use_llm: bool | None = None


class ChatReference(BaseModel):
    ref_id: str
    title: str
    document_id: str | None = None
    edition: int | None = None
    edition_label: str | None = None
    edition_display: str | None = None
    publication_date: str | None = None
    publication_date_display: str | None = None
    page_number: int | None = None
    lifecycle_kind: str | None = None
    lifecycle_label: str | None = None
    snippet: str = ""
    provenance: str = "local"
    source_badge: str = "Índice DOM"
    pdf_mirrored: bool = False
    official_url: str | None = None
    viewer_url: str | None = None
    download_url: str | None = None


class ChatResponse(BaseModel):
    status: Literal["ok", "not_found", "blocked", "error"]
    intent: str
    answer: str
    refusal_reason: str | None = None
    clarification_prompt: str | None = None
    coverage_warning: str
    references: list[ChatReference] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    reconciliation: dict[str, Any] = Field(default_factory=dict)
    sources_used: list[str] = Field(default_factory=list)
    pmb_live_status: str = "disabled"
    planner_mode: str = "deterministic"
    synthesizer_mode: str = "deterministic"
    fallback_reason: str | None = None
    query_original: str
    query_resolved: str
    acronyms_expanded: dict[str, list[str]] = Field(default_factory=dict)
    sub_queries: list[str] = Field(default_factory=list)
    duration_ms: int = 0
    stages: list[dict[str, Any]] = Field(default_factory=list)


def _run_chat_pipeline(body: ChatRequest, *, on_stage=None) -> dict[str, Any]:
    hist = [t.model_dump() for t in body.history]
    plan = plan_chat_query(
        body.message,
        history=hist,
        year=body.year or None,
        use_llm=body.use_llm,
    )
    retrieval = execute_chat_retrieval(
        plan,
        municipality=body.municipality,
        year=body.year or None,
        use_pmb_live=body.use_pmb_live,
        on_stage=on_stage,
    )
    if on_stage and not plan.blocked:
        on_stage("synthesize", {"evidences": retrieval["reconciled"]["total_evidences"]})
    return synthesize_chat_response(
        body.message,
        plan,
        retrieval,
        history=hist,
        use_llm=body.use_llm,
    )


@router.get("/config")
def get_public_config() -> dict[str, Any]:
    """Configuração pública (marca configurável pós-Aula 9 + flags de capacidade)."""
    brand_name = (os.getenv("OFICIO_BRAND_NAME") or "Ofício Claro").strip() or "Ofício Claro"
    brand_short = (os.getenv("OFICIO_BRAND_SHORT") or "").strip()
    if not brand_short:
        initials = "".join(w[0].upper() for w in brand_name.split() if w)[:2]
        brand_short = initials or "OC"
    brand_subtitle = (
        os.getenv("OFICIO_BRAND_SUBTITLE") or "Diário Oficial · Prefeitura de Bauru"
    ).strip()
    return {
        "brand_name": brand_name,
        "brand_short": brand_short[:4],
        "brand_subtitle": brand_subtitle,
        "puv_headline": "Resposta direta sobre atos do Diário Oficial de Bauru",
        "puv_subheadline": (
            "Com histórico cruzado e os PDFs oficiais para baixar — "
            "sem garimpar edições nem depender de improviso."
        ),
        "pmb_live_enabled": pmb_search_enabled(),
    }


@router.post("/chat", response_model=ChatResponse)
def post_chat(request: Request, body: ChatRequest) -> dict[str, Any]:
    enforce_rate_limit(request, "chat")
    return _run_chat_pipeline(body)


@router.post("/chat/stream")
def post_chat_stream(request: Request, body: ChatRequest) -> StreamingResponse:
    """SSE com estágios reais do planejamento, retrieval em 2 ondas e síntese."""
    enforce_rate_limit(request, "chat")

    def event_gen():
        q: queue.Queue[dict[str, Any] | None] = queue.Queue()

        def on_stage(name: str, detail: dict[str, Any] | None) -> None:
            q.put(
                {
                    "event": "stage",
                    "stage": name,
                    "label": _STAGE_LABELS.get(name, name),
                    "detail": detail or {},
                }
            )

        holder: dict[str, Any] = {}

        def worker() -> None:
            try:
                holder["result"] = _run_chat_pipeline(body, on_stage=on_stage)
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
            err_payload = {"event": "error", "message": holder["error"]}
            yield f"data: {json.dumps(err_payload, ensure_ascii=False)}\n\n"
            return

        payload = ChatResponse(**holder["result"]).model_dump()
        yield f"data: {json.dumps({'event': 'result', 'payload': payload}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
