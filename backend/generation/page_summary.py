"""Resumo contextual: por que o termo aparece nas páginas N-1, N e N+1."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from backend.processing.act_kind import classify_act_kind
from backend.retrieval.match_policy import distinctive_tokens, normalize, token_in_text
from backend.retrieval.page_context import load_adjacent_pages

_ACT_HEAD_RE = re.compile(
    r"\b("
    r"DECRETO(?:\s+MUNICIPAL)?|PORTARIA(?:\s+GS)?|RESOLU[CÇ][AÃ]O|"
    r"LEI(?:\s+COMPLEMENTAR)?|EDITAL|ATA|DESPACHO"
    r")\b"
    r"(?:\s+N[ºO°\.]*\s*[\d.]+(?:/\d{2,4})?)?",
    re.IGNORECASE,
)

_MAX_PAGE_CHARS = 2800
_MAX_WINDOW = 420


def _clip(text: str, limit: int = _MAX_PAGE_CHARS) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) <= limit:
        return t
    return t[: limit - 1].rstrip() + "…"


def _window_around_query(text: str, query: str, *, limit: int = _MAX_WINDOW) -> str:
    blob = text or ""
    if not blob.strip():
        return ""
    anchors = distinctive_tokens(query) or [
        w for w in normalize(query).split() if len(w) > 2
    ]
    norm_blob = normalize(blob)
    pos = -1
    for anchor in anchors:
        if not anchor:
            continue
        idx = norm_blob.find(anchor)
        if idx >= 0:
            pos = idx
            break
    if pos < 0:
        return _clip(blob, limit)
    # Aproxima offset no texto original pela razão de tamanhos.
    ratio = len(blob) / max(1, len(norm_blob))
    center = int(pos * ratio)
    half = limit // 2
    start = max(0, center - half)
    end = min(len(blob), start + limit)
    start = max(0, end - limit)
    chunk = blob[start:end].strip()
    if start > 0:
        chunk = "…" + chunk
    if end < len(blob):
        chunk = chunk + "…"
    return re.sub(r"\s+", " ", chunk)


def _find_act_label(text: str) -> str | None:
    m = _ACT_HEAD_RE.search(text or "")
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(0)).strip()


def _kind_label(kind: str) -> str | None:
    return {
        "exoneracao": "exoneração",
        "nomeacao": "nomeação",
        "portaria": "portaria",
        "decreto": "decreto",
        "ata": "ata",
    }.get(kind)


def build_deterministic_why_summary(
    query: str,
    *,
    hit_page: int,
    pages: dict[int, str],
) -> str:
    """Monta 2–4 frases só com o texto das páginas vizinhas."""
    q = (query or "").strip() or "o termo buscado"
    page_n = pages.get(hit_page) or ""
    page_prev = pages.get(hit_page - 1) or ""
    page_next = pages.get(hit_page + 1) or ""

    window = _window_around_query(page_n, q)
    act = _find_act_label(page_n) or _find_act_label(page_prev) or _find_act_label(
        page_next
    )
    kind = classify_act_kind(page_n or page_prev or page_next)
    kind_pt = _kind_label(kind)

    parts: list[str] = []
    if act:
        parts.append(
            f"“{q}” aparece na página {hit_page} no contexto de {act}."
        )
    elif kind_pt:
        parts.append(
            f"“{q}” aparece na página {hit_page} em um trecho de {kind_pt}."
        )
    else:
        parts.append(f"“{q}” aparece na página {hit_page} deste documento.")

    if window:
        parts.append(f"No trecho central: {window}")

    neighbors: list[str] = []
    if page_prev:
        prev_act = _find_act_label(page_prev)
        neighbors.append(
            f"a página {hit_page - 1}"
            + (f" ({prev_act})" if prev_act else "")
        )
    if page_next:
        next_act = _find_act_label(page_next)
        neighbors.append(
            f"a página {hit_page + 1}"
            + (f" ({next_act})" if next_act else "")
        )
    if neighbors:
        if len(neighbors) == 1:
            parts.append(
                f"O entorno imediato inclui {neighbors[0]}, usada para situar a ocorrência."
            )
        else:
            parts.append(
                f"O entorno imediato inclui {neighbors[0]} e {neighbors[1]}, "
                "usadas para situar a ocorrência."
            )

    return " ".join(parts)


def _groq_summary_enabled() -> bool:
    if os.getenv("OFICIO_GROQ_SUMMARY", "1").strip().lower() in ("0", "false", "no"):
        return False
    return bool((os.getenv("GROQ_API_KEY") or "").strip())


def _summarize_with_groq(
    query: str,
    *,
    hit_page: int,
    pages: dict[int, str],
) -> str | None:
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        return None
    model = (os.getenv("GROQ_MODEL") or "llama-3.1-8b-instant").strip()
    blocks = []
    for page in sorted(pages):
        marker = " (página da ocorrência)" if page == hit_page else ""
        blocks.append(
            f"--- Página {page}{marker} ---\n{_clip(pages[page], 1800)}"
        )
    system = (
        "Você resume publicações oficiais do município de Bauru. "
        "Explique em português, em 2 a 4 frases, por que o termo buscado "
        "aparece nesse trecho, usando APENAS o texto das páginas fornecidas "
        "(atual, anterior e próxima). Não invente números, datas, nomes ou atos. "
        "Responda só o resumo, sem markdown."
    )
    user = (
        f"Termo buscado: {query}\n"
        f"Página da ocorrência: {hit_page}\n\n"
        + "\n\n".join(blocks)
    )
    body = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 220,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        text = (
            (((payload.get("choices") or [{}])[0]).get("message") or {}).get("content")
            or ""
        ).strip()
        if not text or len(text) < 20:
            return None
        # Evita alucinação grosseira de ano ausente do corpus das 3 páginas.
        joined = normalize(" ".join(pages.values()))
        for year in re.findall(r"\b(?:19|20)\d{2}\b", text):
            if year not in joined:
                return None
        return text
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        json.JSONDecodeError,
        TypeError,
        ValueError,
        KeyError,
    ):
        return None


def summarize_hit_context(
    *,
    document_id: str,
    page: int,
    query: str,
    radius: int = 1,
) -> dict[str, Any]:
    packed = load_adjacent_pages(document_id, page, radius=radius)
    pages_raw = {
        int(k): v for k, v in (packed.get("pages") or {}).items() if str(k).isdigit()
    }
    hit_page = int(packed.get("hit_page") or page or 1)
    if not pages_raw:
        return {
            "document_id": document_id,
            "page": hit_page,
            "pages_used": [],
            "query": query,
            "summary": (
                "Não há texto das páginas vizinhas disponível neste servidor "
                "para montar o resumo. O trecho indexado segue abaixo, quando houver."
            ),
            "excerpt": "",
            "mode": "unavailable",
            "source": "none",
        }

    excerpt = _window_around_query(pages_raw.get(hit_page) or "", query)
    draft = build_deterministic_why_summary(
        query, hit_page=hit_page, pages=pages_raw
    )
    mode = "deterministic"
    summary = draft
    if _groq_summary_enabled():
        polished = _summarize_with_groq(query, hit_page=hit_page, pages=pages_raw)
        if polished:
            # Confere se o termo (ou âncora) ainda é citado / contexto não vazio.
            anchors = distinctive_tokens(query) or normalize(query).split()
            norm_sum = normalize(polished)
            if any(token_in_text(a, norm_sum) or a in norm_sum for a in anchors if a):
                summary = polished
                mode = "groq"
            else:
                # Aceita polish sem repetir o nome se falar da página/ato.
                if f"página {hit_page}" in polished.lower() or "pagina" in norm_sum:
                    summary = polished
                    mode = "groq"

    return {
        "document_id": document_id,
        "page": hit_page,
        "pages_used": list(packed.get("pages_used") or sorted(pages_raw)),
        "query": query,
        "summary": summary,
        "excerpt": excerpt,
        "mode": mode,
        "source": packed.get("source") or "none",
    }
