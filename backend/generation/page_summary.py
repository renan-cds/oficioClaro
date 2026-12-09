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

# Nome em maiúsculas + matrícula/código numérico (quadro/lista do DOM).
_ROSTER_ROW_RE = re.compile(
    r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ '`.\-]{3,90}?)\s+(\d{7,12})\b"
)

_MAX_PAGE_CHARS = 2800
_MAX_WINDOW = 280
_MAX_SUMMARY_CHARS = 520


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


def _clean_roster_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip(" .-"))


def extract_roster_rows(text: str) -> list[tuple[str, str]]:
    """Extrai pares (nome, código) de listas/quadros achatados no texto do PDF."""
    rows: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for match in _ROSTER_ROW_RE.finditer(text or ""):
        name = _clean_roster_name(match.group(1))
        code = match.group(2)
        if len(name) < 5 or " " not in name:
            continue
        # Evita capturar cabeçalhos tipo "LEI COMPLEMENTAR 0000000001".
        if _ACT_HEAD_RE.search(name):
            continue
        key = (normalize(name), code)
        if key in seen:
            continue
        seen.add(key)
        rows.append((name, code))
    return rows


def _match_roster_index(rows: list[tuple[str, str]], query: str) -> int | None:
    anchors = distinctive_tokens(query) or [
        w for w in normalize(query).split() if len(w) > 2
    ]
    if not anchors:
        return None
    best_i: int | None = None
    best_score = 0
    for i, (name, _code) in enumerate(rows):
        norm_name = normalize(name)
        score = sum(1 for a in anchors if a and token_in_text(a, norm_name))
        if score > best_score:
            best_score = score
            best_i = i
    if best_i is None or best_score <= 0:
        return None
    # Exige pelo menos metade das âncoras (nomes compostos).
    need = max(1, (len(anchors) + 1) // 2)
    if best_score < need:
        return None
    return best_i


def build_excerpt_payload(text: str, query: str) -> dict[str, Any]:
    """Trecho para a UI: texto curto ou tabela (nome/matrícula) quando o PDF é quadro."""
    rows = extract_roster_rows(text)
    idx = _match_roster_index(rows, query) if rows else None
    if idx is not None and len(rows) >= 3:
        start = max(0, idx - 2)
        end = min(len(rows), idx + 3)
        slice_rows = rows[start:end]
        focus_name, focus_code = rows[idx]
        return {
            "excerpt": f"{focus_name}  {focus_code}",
            "excerpt_kind": "table",
            "excerpt_headers": ["Nome", "Matrícula / código"],
            "excerpt_rows": [[n, c] for n, c in slice_rows],
            "excerpt_focus": [focus_name, focus_code],
        }
    excerpt = _window_around_query(text, query)
    return {
        "excerpt": excerpt,
        "excerpt_kind": "text",
        "excerpt_headers": [],
        "excerpt_rows": [],
        "excerpt_focus": [],
    }


def build_deterministic_why_summary(
    query: str,
    *,
    hit_page: int,
    pages: dict[int, str],
) -> str:
    """Monta 2–4 frases só com o texto das páginas vizinhas (sem dump de lista)."""
    q = (query or "").strip() or "o termo buscado"
    page_n = pages.get(hit_page) or ""
    page_prev = pages.get(hit_page - 1) or ""
    page_next = pages.get(hit_page + 1) or ""

    # Preferir ato na própria página; depois a seguinte (continuação); por último a anterior.
    act = (
        _find_act_label(page_n)
        or _find_act_label(page_next)
        or _find_act_label(page_prev)
    )
    kind = classify_act_kind(page_n or page_prev or page_next)
    kind_pt = _kind_label(kind)

    roster = extract_roster_rows(page_n)
    roster_i = _match_roster_index(roster, q) if roster else None

    parts: list[str] = []
    if roster_i is not None:
        name, code = roster[roster_i]
        if act:
            parts.append(
                f"“{q}” aparece na página {hit_page} como {name} "
                f"(matrícula/código {code}), em um quadro de nomes no contexto de {act}."
            )
        else:
            parts.append(
                f"“{q}” aparece na página {hit_page} como {name} "
                f"(matrícula/código {code}), em um quadro/lista de nomes publicados."
            )
    elif act:
        parts.append(f"“{q}” aparece na página {hit_page} no contexto de {act}.")
    elif kind_pt:
        parts.append(
            f"“{q}” aparece na página {hit_page} em um trecho de {kind_pt}."
        )
    else:
        parts.append(f"“{q}” aparece na página {hit_page} deste documento.")

    # Janela curta só se NÃO for roster (evita o "lixo" de nomes colados).
    if roster_i is None:
        window = _window_around_query(page_n, q, limit=180)
        if window and normalize(q) not in normalize(window):
            # Preferir não repetir o nome cru se a janela for só ruído.
            pass
        elif window and len(window) <= 180:
            # Uma frase curta de apoio, sem prefixo "No trecho central:".
            clipped = window if len(window) <= 140 else window[:139].rstrip() + "…"
            parts.append(f"Trecho próximo: {clipped}")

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

    text = " ".join(parts)
    if len(text) > _MAX_SUMMARY_CHARS:
        text = text[: _MAX_SUMMARY_CHARS - 1].rstrip() + "…"
    return text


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
        "Explique em português, em 2 a 4 frases curtas, por que o termo buscado "
        "aparece nesse trecho, usando APENAS o texto das páginas fornecidas "
        "(atual, anterior e próxima). "
        "Se o termo estiver em uma lista/tabela de nomes com matrícula, diga isso "
        "e cite só o nome e o código da pessoa buscada — NÃO copie a lista inteira. "
        "Não invente números, datas, nomes ou atos. "
        "Responda só o resumo, sem markdown e sem colar trechos longos."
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
        if len(text) > _MAX_SUMMARY_CHARS:
            text = text[: _MAX_SUMMARY_CHARS - 1].rstrip() + "…"
        # Rejeita "resumo" que só despeja a lista de nomes.
        if len(extract_roster_rows(text)) >= 4:
            return None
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
    empty_excerpt = {
        "excerpt": "",
        "excerpt_kind": "text",
        "excerpt_headers": [],
        "excerpt_rows": [],
        "excerpt_focus": [],
    }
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
            **empty_excerpt,
            "mode": "unavailable",
            "source": "none",
        }

    excerpt_payload = build_excerpt_payload(pages_raw.get(hit_page) or "", query)
    draft = build_deterministic_why_summary(
        query, hit_page=hit_page, pages=pages_raw
    )
    mode = "deterministic"
    summary = draft
    if _groq_summary_enabled():
        polished = _summarize_with_groq(query, hit_page=hit_page, pages=pages_raw)
        if polished:
            anchors = distinctive_tokens(query) or normalize(query).split()
            norm_sum = normalize(polished)
            if any(token_in_text(a, norm_sum) or a in norm_sum for a in anchors if a):
                summary = polished
                mode = "groq"
            elif f"página {hit_page}" in polished.lower() or "pagina" in norm_sum:
                summary = polished
                mode = "groq"

    return {
        "document_id": document_id,
        "page": hit_page,
        "pages_used": list(packed.get("pages_used") or sorted(pages_raw)),
        "query": query,
        "summary": summary,
        **excerpt_payload,
        "mode": mode,
        "source": packed.get("source") or "none",
    }
