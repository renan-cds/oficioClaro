"""Perguntas e respostas com IA restritas exclusivamente ao PDF/edição de um card."""

from __future__ import annotations

from contextvars import ContextVar
import os
import re
import sqlite3
from typing import Any

from backend.api.safe_paths import sanitize_document_id
from backend.generation.groq_http import clean_groq_api_key, groq_chat_completion
from backend.indexing.database import connect, db_path
from backend.retrieval.match_policy import (
    CHAT_NOISE,
    STOPWORDS,
    distinctive_tokens,
    normalize,
)
from backend.retrieval.page_context import load_adjacent_pages
from backend.retrieval.query_guard import assess_query_guard

_TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ0-9]+")
_PAGE_CITE_RE = re.compile(r"\bp(?:ágina|agina|\.)\s*(\d{1,4})\b", re.IGNORECASE)
_MAX_CONTEXT_CHARS = 9600
_MAX_PAGE_SLICE = 2400
_MAX_ANSWER_CHARS = 1100
_MAX_HISTORY_TURNS = 4
_LAST_GROQ_ERR: ContextVar[str | None] = ContextVar("_LAST_GROQ_ERR", default=None)


def _groq_qa_enabled() -> bool:
    if os.getenv("OFICIO_GROQ_QA", "1").strip().lower() in ("0", "false", "no"):
        return False
    return bool(clean_groq_api_key())


def _document_meta(document_id: str) -> dict[str, Any]:
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        return {}
    try:
        conn = connect(db_path())
    except (OSError, sqlite3.Error):
        return {}
    try:
        row = conn.execute(
            """
            SELECT document_id, publication_date, edition, edition_label,
                   source_url, page_count
            FROM documents
            WHERE document_id = ?
            """,
            (doc_id,),
        ).fetchone()
        return dict(row) if row else {}
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def _search_pages_within_document(
    document_id: str,
    question: str,
    *,
    limit: int = 5,
) -> dict[int, str]:
    """Busca páginas mais relevantes para a pergunta DENTRO deste único document_id."""
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        return {}

    terms: list[str] = []
    for raw in _TOKEN_RE.findall(question or ""):
        norm = normalize(raw)
        if len(norm) <= 2 or norm in STOPWORDS or norm in CHAT_NOISE:
            continue
        if norm not in terms:
            terms.append(norm)
    if not terms:
        return {}

    try:
        conn = connect(db_path())
    except (OSError, sqlite3.Error):
        return {}

    pages_by_num: dict[int, list[str]] = {}
    try:
        rows = conn.execute(
            """
            SELECT page_number, text
            FROM chunks
            WHERE document_id = ?
            ORDER BY page_number, rowid
            """,
            (doc_id,),
        ).fetchall()
        for row in rows:
            pnum = int(row["page_number"])
            txt = (row["text"] or "").strip()
            if not txt:
                continue
            bucket = pages_by_num.setdefault(pnum, [])
            if txt not in bucket:
                bucket.append(txt)
    except sqlite3.Error:
        return {}
    finally:
        conn.close()

    if not pages_by_num:
        return {}

    phrase = " ".join(terms[:4])
    scored: list[tuple[float, int, str]] = []
    for pnum, parts in pages_by_num.items():
        full_text = "\n".join(parts)
        norm_text = normalize(full_text)
        hits = sum(1 for t in terms if t in norm_text)
        if hits == 0:
            continue
        score = float(hits)
        if len(terms) >= 2 and phrase in norm_text:
            score += 2.5
        scored.append((score, -pnum, full_text))

    scored.sort(reverse=True)
    out: dict[int, str] = {}
    for _, neg_pnum, full_text in scored[:limit]:
        out[-neg_pnum] = full_text
    return out


def _slice_around_terms(text: str, terms: list[str], max_len: int) -> str:
    """Recorta uma página longa em volta dos termos da pergunta em vez de cortar do início."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_len:
        return cleaned
    if not terms:
        return cleaned[: max_len - 1].rstrip() + "…"

    norm = normalize(cleaned)
    best_pos = -1
    best_hits = 0
    window_norm = max(300, int(max_len * 0.7))
    # Avalia posições onde qualquer termo da pergunta aparece e escolhe a janela mais densa.
    checked: set[int] = set()
    for term in terms:
        start_idx = 0
        for _ in range(6):
            idx = norm.find(term, start_idx)
            if idx < 0:
                break
            bucket = idx // 120
            if bucket not in checked:
                checked.add(bucket)
                win_start = max(0, idx - window_norm // 3)
                win_end = min(len(norm), win_start + window_norm)
                seg = norm[win_start:win_end]
                hits = sum(1 for t in terms if t in seg)
                if hits > best_hits:
                    best_hits = hits
                    best_pos = idx
            start_idx = idx + len(term)

    if best_pos < 0:
        return cleaned[: max_len - 1].rstrip() + "…"

    ratio = len(cleaned) / max(1, len(norm))
    center = int(best_pos * ratio)
    start = max(0, center - max_len // 3)
    end = min(len(cleaned), start + max_len)
    if end == len(cleaned):
        start = max(0, end - max_len)
    snippet = cleaned[start:end].strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(cleaned):
        snippet = snippet + "…"
    return snippet


def _select_context_pages(
    document_id: str,
    hit_page: int,
    question: str,
) -> tuple[dict[int, str], str]:
    """Combina páginas vizinhas ao card + páginas da mesma edição que respondem à pergunta."""
    packed = load_adjacent_pages(document_id, hit_page, radius=2)
    adj_pages = {
        int(k): v
        for k, v in (packed.get("pages") or {}).items()
        if str(k).isdigit() and (v or "").strip()
    }
    matched_pages = _search_pages_within_document(document_id, question, limit=5)

    q_terms = [
        normalize(raw)
        for raw in _TOKEN_RE.findall(question or "")
        if len(normalize(raw)) > 2
        and normalize(raw) not in STOPWORDS
        and normalize(raw) not in CHAT_NOISE
    ]

    # Prioridade: página da ocorrência, páginas encontradas pela pergunta, vizinhas imediatas.
    priority_order: list[int] = []
    for p in [hit_page, *matched_pages.keys(), hit_page + 1, hit_page - 1, hit_page + 2, hit_page - 2]:
        if p >= 1 and p not in priority_order:
            if p in matched_pages or p in adj_pages:
                priority_order.append(p)

    merged: dict[int, str] = {}
    budget = _MAX_CONTEXT_CHARS
    for p in priority_order[:6]:
        text = adj_pages.get(p) or matched_pages.get(p) or ""
        if not text.strip():
            continue
        page_limit = 3400 if p == hit_page else _MAX_PAGE_SLICE
        cleaned = _slice_around_terms(text, q_terms, page_limit)
        if len(cleaned) > budget and merged:
            break
        merged[p] = cleaned
        budget -= len(cleaned)
        if budget <= 400:
            break

    source = packed.get("source") or ("chunks" if merged else "none")
    return merged, source


def _build_citations(
    pages_used: list[int],
    answer: str,
    source_url: str | None,
) -> list[dict[str, Any]]:
    cited_in_text = [int(m) for m in _PAGE_CITE_RE.findall(answer or "") if m.isdigit()]
    ordered: list[int] = []
    for p in cited_in_text:
        if p in pages_used and p not in ordered:
            ordered.append(p)
    if not ordered:
        ordered = list(pages_used[:3])
    base = (source_url or "").split("#")[0]
    return [
        {
            "page": p,
            "pdf_url": f"{base}#page={p}" if base else None,
        }
        for p in ordered
    ]


def _deterministic_fallback(
    question: str,
    *,
    hit_page: int,
    pages: dict[int, str],
) -> str:
    anchors = distinctive_tokens(question) or [
        w for w in normalize(question).split() if len(w) > 2
    ]
    best_page = hit_page if hit_page in pages else next(iter(pages))
    best_score = -1
    for p, txt in pages.items():
        nt = normalize(txt)
        score = sum(1 for a in anchors if a and a in nt)
        if p == hit_page:
            score += 0.5
        if score > best_score:
            best_score = score
            best_page = p

    blob = pages.get(best_page, "")
    norm_blob = normalize(blob)
    pos = -1
    for a in anchors:
        idx = norm_blob.find(a)
        if idx >= 0:
            pos = idx
            break
    if pos >= 0:
        ratio = len(blob) / max(1, len(norm_blob))
        center = int(pos * ratio)
        start = max(0, center - 160)
        end = min(len(blob), start + 340)
        snippet = blob[start:end].strip()
        if start > 0:
            snippet = "…" + snippet
        if end < len(blob):
            snippet = snippet + "…"
    else:
        snippet = blob[:320].rstrip() + ("…" if len(blob) > 320 else "")

    return (
        f"Trecho mais próximo encontrado na página {best_page} desta edição "
        f"(modo sem IA no momento): {snippet}"
    )


def _ask_groq(
    question: str,
    *,
    hit_page: int,
    pages: dict[int, str],
    meta: dict[str, Any],
    history: list[dict[str, str]] | None = None,
) -> str | None:
    _LAST_GROQ_ERR.set(None)
    if not clean_groq_api_key():
        _LAST_GROQ_ERR.set("no_key")
        return None

    doc_label_parts = []
    if meta.get("edition_label"):
        doc_label_parts.append(f"Edição {meta['edition_label']}")
    elif meta.get("edition"):
        doc_label_parts.append(f"Edição {meta['edition']}")
    if meta.get("publication_date"):
        doc_label_parts.append(f"Data {meta['publication_date']}")
    doc_label = " · ".join(doc_label_parts) or str(meta.get("document_id") or "Edição do DOM")

    blocks = []
    for p in sorted(pages):
        tag = " (página do card)" if p == hit_page else ""
        blocks.append(f"--- Página {p}{tag} ---\n{pages[p]}")
    context_text = "\n\n".join(blocks)

    system = (
        "Você é o assistente do Ofício Claro para tirar dúvidas sobre UMA edição específica "
        "do Diário Oficial do Município de Bauru. "
        "Responda em português, em 2 a 5 frases objetivas e diretas, usando EXCLUSIVAMENTE "
        "os trechos fornecidos desta edição. "
        "Explique claramente o que foi decidido, estabelecido, alterado ou exigido em relação à pergunta. "
        "Cite sempre a(s) página(s) consultada(s) entre parênteses, ex.: (p. 4). "
        "Se a informação pedida NÃO constar nos trechos fornecidos desta edição, diga claramente "
        "que não consta nos trechos consultados deste documento. "
        "Nunca invente números, datas, valores, nomes ou prazos. "
        "Não repita a pergunta do usuário no início e não use markdown pesado (sem títulos # ou tabelas)."
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": (
                f"Documento selecionado: {doc_label}\n"
                f"Trechos disponíveis desta edição:\n\n{context_text}"
            ),
        },
        {
            "role": "assistant",
            "content": "Entendido. Vou responder apenas com base nesses trechos desta edição, citando as páginas.",
        },
    ]

    for turn in (history or [])[-_MAX_HISTORY_TURNS * 2 :]:
        role = (turn.get("role") or "").strip().lower()
        content = (turn.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content[:500]})

    messages.append({"role": "user", "content": question.strip()[:300]})

    text, err = groq_chat_completion(
        messages=messages,
        temperature=0.15,
        max_tokens=360,
        timeout=15.0,
    )
    if err or not text:
        _LAST_GROQ_ERR.set(err or "empty_response")
        return None
    if len(text) < 12:
        _LAST_GROQ_ERR.set("too_short")
        return None
    if len(text) > _MAX_ANSWER_CHARS:
        text = text[: _MAX_ANSWER_CHARS - 1].rstrip() + "…"
    return text


def answer_document_question(
    *,
    document_id: str,
    page: int,
    question: str,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    doc_id = sanitize_document_id(document_id) or ""
    q = (question or "").strip()
    hit_page = max(1, int(page or 1))

    # Bloqueia apenas prompt injection / pedidos claramente fora de contexto;
    # perguntas curtas ("o que foi decidido?", "quais prazos?") são válidas no escopo do PDF.
    guard = assess_query_guard(q)
    if guard.blocked and guard.refusal_reason in {"malicious_prompt", "out_of_scope_topic"}:
        return {
            "document_id": doc_id,
            "page": hit_page,
            "question": q,
            "answer": (
                "Aqui só respondo perguntas sobre o conteúdo deste documento oficial "
                "selecionado. Pergunte, por exemplo, o que foi decidido, regras, prazos ou nomes citados."
            ),
            "pages_used": [],
            "citations": [],
            "mode": "guard",
            "source": "none",
        }

    pages, source = _select_context_pages(doc_id, hit_page, q)
    if not pages:
        return {
            "document_id": doc_id,
            "page": hit_page,
            "question": q,
            "answer": (
                "Não há texto indexado disponível para esta edição neste servidor. "
                "Use o botão Abrir PDF para consultar o arquivo oficial."
            ),
            "pages_used": [],
            "citations": [],
            "mode": "unavailable",
            "source": "none",
        }

    meta = _document_meta(doc_id)
    pages_used = sorted(pages.keys())

    answer = None
    mode = "deterministic"
    fallback_reason: str | None = None
    if _groq_qa_enabled():
        _LAST_GROQ_ERR.set(None)
        answer = _ask_groq(
            q,
            hit_page=hit_page,
            pages=pages,
            meta=meta,
            history=history,
        )
        if answer:
            mode = "groq"
        else:
            fallback_reason = _LAST_GROQ_ERR.get() or "groq_unavailable"
    else:
        fallback_reason = "disabled_or_no_key"

    if not answer:
        answer = _deterministic_fallback(q, hit_page=hit_page, pages=pages)

    citations = _build_citations(pages_used, answer, meta.get("source_url"))
    payload: dict[str, Any] = {
        "document_id": doc_id,
        "page": hit_page,
        "question": q,
        "answer": answer,
        "pages_used": pages_used,
        "citations": citations,
        "mode": mode,
        "source": source,
    }
    if fallback_reason:
        payload["fallback_reason"] = fallback_reason
    return payload
