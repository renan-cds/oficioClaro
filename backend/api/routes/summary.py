"""Resumo contextual da ocorrência (páginas N-1, N, N+1)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.api.rate_limit import enforce_rate_limit
from backend.api.safe_paths import sanitize_document_id
from backend.generation.document_qa import answer_document_question
from backend.generation.page_summary import summarize_hit_context

router = APIRouter(prefix="/api", tags=["summary"])


class SummaryResponse(BaseModel):
    document_id: str
    page: int
    pages_used: list[int] = Field(default_factory=list)
    query: str
    summary: str
    excerpt: str = ""
    excerpt_kind: str = "text"
    excerpt_headers: list[str] = Field(default_factory=list)
    excerpt_rows: list[list[str]] = Field(default_factory=list)
    excerpt_focus: list[str] = Field(default_factory=list)
    mode: str = "deterministic"
    source: str = "none"


class DocumentQATurn(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=600)


class DocumentQARequest(BaseModel):
    document_id: str = Field(..., min_length=3, max_length=120)
    page: int = Field(1, ge=1, le=5000)
    question: str = Field(..., min_length=2, max_length=300)
    history: list[DocumentQATurn] = Field(default_factory=list, max_length=8)


class DocumentQACitation(BaseModel):
    page: int
    pdf_url: str | None = None


class DocumentQAResponse(BaseModel):
    document_id: str
    page: int
    question: str
    answer: str
    pages_used: list[int] = Field(default_factory=list)
    citations: list[DocumentQACitation] = Field(default_factory=list)
    mode: str = "deterministic"
    source: str = "none"
    fallback_reason: str | None = None


@router.get("/summary", response_model=SummaryResponse)
def get_page_summary(
    request: Request,
    document_id: str = Query(..., min_length=3, max_length=120),
    page: int = Query(..., ge=1, le=5000),
    query: str = Query(..., min_length=1, max_length=200),
) -> dict[str, Any]:
    """Explica por que o termo aparece, com base nas páginas vizinha/atual/próxima."""
    enforce_rate_limit(request, "summary")
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id inválido.")
    payload = summarize_hit_context(
        document_id=doc_id,
        page=page,
        query=query.strip(),
        radius=2,
    )
    if payload.get("source") == "none" and not (payload.get("summary") or "").strip():
        raise HTTPException(status_code=404, detail="Texto das páginas indisponível")
    return payload


@router.post("/document-qa", response_model=DocumentQAResponse)
def post_document_qa(
    request: Request,
    body: DocumentQARequest,
) -> dict[str, Any]:
    """Responde perguntas de aprofundamento usando exclusivamente a edição selecionada."""
    enforce_rate_limit(request, "document_qa")
    doc_id = sanitize_document_id(body.document_id)
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id inválido.")
    return answer_document_question(
        document_id=doc_id,
        page=body.page,
        question=body.question.strip(),
        history=[t.model_dump() for t in body.history],
    )
