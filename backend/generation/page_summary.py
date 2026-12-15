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

_NAME_TOKEN = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ '`.\-]{3,90}?"
# Nome + código (ordem comum em texto achatado).
_ROSTER_NAME_CODE_RE = re.compile(rf"({_NAME_TOKEN})\s+(\d{{7,12}})\b")
# Código + nome (comum em listas INSCRIÇÃO/NOME do DOM).
_ROSTER_CODE_NAME_RE = re.compile(
    rf"(?m)^\s*(\d{{7,12}})\s*\n\s*({_NAME_TOKEN})\s*$"
)
_ROSTER_CODE_NAME_FLAT_RE = re.compile(
    rf"\b(\d{{7,12}})\s+({_NAME_TOKEN})(?=\s+\d{{7,12}}\b|\s*$)"
)

_INSCRICAO_HEADER_RE = re.compile(
    r"INSCRI[CÇ][AÃ]O\s*(?:\n|\s)+NOME",
    re.IGNORECASE,
)
_MATRICULA_HEADER_RE = re.compile(
    r"\bMATR[IÍ]CULA\b",
    re.IGNORECASE,
)

_CONCURSO_TITLE_RE = re.compile(
    r"EDITAL DE CONVOCA[CÇ][AÃ]O PARA PROVA OBJETIVA"
    r"(?:\s+E ENTREGA DE T[IÍ]TULOS)?"
    r"(?:\s+DO CONCURSO P[UÚ]BLICO)?"
    r"(?:\s+PARA O CARGO(?: EFETIVO)? DE\s+(.+?))?"
    r"(?:\s*[-–—]\s*EDITAL\s*([\d./]+))",
    re.IGNORECASE | re.DOTALL,
)
_CONCURSO_CARGO_RE = re.compile(
    r"(?:inscritos no |regido pelo )?"
    r"Concurso P[uú]blico para o Cargo(?: Efetivo)? de\s+"
    r"([^,.\n]{8,140}?)(?=\s+para a realiza|\s*[,.]|\s+nos termos|\s+Edital|$)",
    re.IGNORECASE,
)
_EDITAL_NUM_RE = re.compile(r"\bEdital\s*(?:n[ºo°\.]*\s*)?(\d{1,3}/\d{4})\b", re.I)
_PROVA_RE = re.compile(r"\bPROVA OBJETIVA\b", re.I)
_SALA_RE = re.compile(r"\bSALA\s+(\d{2,4})\b", re.I)

_MAX_PAGE_CHARS = 2800
_MAX_WINDOW = 280
_MAX_SUMMARY_CHARS = 640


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


def _valid_roster_name(name: str) -> bool:
    if len(name) < 5 or " " not in name:
        return False
    if _ACT_HEAD_RE.search(name):
        return False
    # Evita cabeçalhos/salas.
    if re.search(r"\b(?:SALA|ANDAR|INSCRI|NOME|QUADRO)\b", name, re.I):
        return False
    return True


def detect_code_role(*texts: str) -> str:
    """Papel do número ao lado do nome: inscrição de concurso ou matrícula."""
    blob = "\n".join(t for t in texts if t)
    if _INSCRICAO_HEADER_RE.search(blob) or re.search(
        r"\bINSCRI[CÇ][AÃ]O\b", blob, re.I
    ):
        if _PROVA_RE.search(blob) or re.search(r"\bCONCURSO\b", blob, re.I):
            return "inscricao"
        return "inscricao"
    if _MATRICULA_HEADER_RE.search(blob):
        return "matricula"
    return "codigo"


def _code_role_label(role: str) -> str:
    return {
        "inscricao": "número de inscrição",
        "matricula": "matrícula funcional",
        "codigo": "código",
    }.get(role, "código")


def _excerpt_headers_for_role(role: str) -> list[str]:
    if role == "inscricao":
        return ["Nome", "Inscrição"]
    if role == "matricula":
        return ["Nome", "Matrícula"]
    return ["Nome", "Código"]


def extract_roster_rows(text: str) -> list[tuple[str, str]]:
    """Extrai pares (nome, código). Prefere ordem código→nome em listas INSCRIÇÃO/NOME."""
    rows: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(name: str, code: str) -> None:
        name = _clean_roster_name(name)
        if not _valid_roster_name(name):
            return
        key = (normalize(name), code)
        if key in seen:
            return
        seen.add(key)
        rows.append((name, code))

    prefer_code_first = bool(_INSCRICAO_HEADER_RE.search(text or ""))
    if prefer_code_first or _ROSTER_CODE_NAME_RE.search(text or ""):
        for match in _ROSTER_CODE_NAME_RE.finditer(text or ""):
            add(match.group(2), match.group(1))
        if len(rows) < 3:
            for match in _ROSTER_CODE_NAME_FLAT_RE.finditer(text or ""):
                add(match.group(2), match.group(1))
    if len(rows) < 3:
        # Fallback / ordem nome→código.
        fallback: list[tuple[str, str]] = []
        seen_fb: set[tuple[str, str]] = set()
        for match in _ROSTER_NAME_CODE_RE.finditer(text or ""):
            name = _clean_roster_name(match.group(1))
            code = match.group(2)
            if not _valid_roster_name(name):
                continue
            key = (normalize(name), code)
            if key in seen_fb:
                continue
            seen_fb.add(key)
            fallback.append((name, code))
        if len(fallback) > len(rows):
            return fallback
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
    need = max(1, (len(anchors) + 1) // 2)
    if best_score < need:
        return None
    return best_i


def infer_roster_purpose(*texts: str) -> str | None:
    """Para que serve o quadro (ex.: convocação para prova de concurso)."""
    blob = "\n".join(t for t in texts if t)
    if not blob.strip():
        return None

    title = _CONCURSO_TITLE_RE.search(blob)
    cargo = None
    edital = None
    if title:
        cargo = re.sub(r"\s+", " ", (title.group(1) or "")).strip(" .;-–—")
        edital = (title.group(2) or "").strip(" .;")
    if not cargo:
        m = _CONCURSO_CARGO_RE.search(blob)
        if m:
            cargo = re.sub(r"\s+", " ", m.group(1)).strip(" .;-–—")
            cargo = re.split(r"\s+para a realiza", cargo, flags=re.I)[0].strip()
    if not edital:
        # Preferir edital próximo de "prova objetiva" / desenvolvimento de sistemas.
        nums = _EDITAL_NUM_RE.findall(blob)
        if nums:
            # Heurística: o edital da convocação costuma aparecer perto de PROVA OBJETIVA.
            near = re.search(
                r"PROVA OBJETIVA.{0,120}?Edital\s*(?:n[ºo°\.]*\s*)?(\d{1,3}/\d{4})"
                r"|Edital\s*(?:n[ºo°\.]*\s*)?(\d{1,3}/\d{4}).{0,120}?PROVA OBJETIVA",
                blob,
                re.I | re.S,
            )
            if near:
                edital = near.group(1) or near.group(2)
            else:
                edital = nums[-1]

    if cargo and _PROVA_RE.search(blob):
        purpose = (
            f"lista de candidatos convocados para a Prova Objetiva do concurso "
            f"para o cargo de {cargo}"
        )
        if edital:
            purpose += f" (Edital {edital})"
        return purpose

    if _PROVA_RE.search(blob) and re.search(r"\bCONCURSO\b", blob, re.I):
        purpose = "lista de candidatos convocados para a Prova Objetiva de concurso público"
        if edital:
            purpose += f" (Edital {edital})"
        return purpose

    if re.search(r"\bNOMEA[CÇ]", blob, re.I):
        return "lista vinculada a nomeação/convocação de servidores"
    if re.search(r"\bEXONERA", blob, re.I):
        return "lista vinculada a exoneração"
    return None


def _sala_near_query(text: str, query: str) -> str | None:
    anchors = distinctive_tokens(query) or [
        w for w in normalize(query).split() if len(w) > 2
    ]
    if not anchors or not text:
        return None
    norm = normalize(text)
    pos = -1
    for a in anchors:
        idx = norm.find(a)
        if idx >= 0:
            pos = idx
            break
    if pos < 0:
        return None
    ratio = len(text) / max(1, len(norm))
    center = int(pos * ratio)
    window = text[max(0, center - 250) : center + 120]
    m = _SALA_RE.search(window)
    return m.group(1) if m else None


def build_excerpt_payload(text: str, query: str) -> dict[str, Any]:
    """Trecho para a UI: texto curto ou tabela (nome/código) quando o PDF é quadro."""
    role = detect_code_role(text)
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
            "excerpt_headers": _excerpt_headers_for_role(role),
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
    page_prev2 = pages.get(hit_page - 2) or ""
    ctx_pages = [page_prev2, page_prev, page_n, page_next]

    # Preferir ato na própria página; depois a seguinte; por último a anterior.
    # Evita "LEI" genérica distante quando o bloco é edital/concurso.
    act = (
        _find_act_label(page_n)
        or _find_act_label(page_prev)
        or _find_act_label(page_prev2)
        or _find_act_label(page_next)
    )
    kind = classify_act_kind(page_n or page_prev or page_next)
    kind_pt = _kind_label(kind)

    roster = extract_roster_rows(page_n)
    roster_i = _match_roster_index(roster, q) if roster else None
    role = detect_code_role(*ctx_pages)
    role_label = _code_role_label(role)
    purpose = infer_roster_purpose(*ctx_pages)
    sala = _sala_near_query(page_n, q)

    parts: list[str] = []
    if roster_i is not None:
        name, code = roster[roster_i]
        head = (
            f"Na página {hit_page}, consta {name}, "
            f"com {role_label} {code}"
        )
        if purpose:
            parts.append(f"{head}, na {purpose}.")
        elif act:
            parts.append(
                f"{head}, em um quadro de nomes no contexto de {act}."
            )
        else:
            parts.append(f"{head}, em um quadro/lista de nomes publicados.")
        if role == "inscricao" and purpose:
            parts.append(
                "Esse número identifica a inscrição do candidato no certame "
                "(não é matrícula funcional de servidor)."
            )
        elif role == "matricula":
            parts.append(
                "A matrícula identifica o vínculo funcional do servidor na publicação."
            )
        if sala:
            parts.append(f"Na lista, a indicação de sala é {sala}.")
    elif act:
        parts.append(f"Ocorrência na página {hit_page} no contexto de {act}.")
    elif kind_pt:
        parts.append(
            f"Ocorrência na página {hit_page} em um trecho de {kind_pt}."
        )
    else:
        parts.append(f"Ocorrência na página {hit_page} deste documento.")

    if roster_i is None:
        window = _window_around_query(page_n, q, limit=180)
        if window and normalize(q) in normalize(window) and len(window) <= 180:
            clipped = window if len(window) <= 140 else window[:139].rstrip() + "…"
            parts.append(f"Trecho próximo: {clipped}")

    # Vizinhos só se ainda não explicamos o propósito do quadro.
    if not purpose:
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
                    f"O entorno imediato inclui {neighbors[0]}, "
                    "usada para situar a ocorrência."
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
        "aparece nesse trecho, usando APENAS o texto das páginas fornecidas. "
        "Se houver lista com número ao lado do nome, diga se o número é "
        "INSCRIÇÃO de concurso ou MATRÍCULA funcional e PARA QUE serve aquela lista "
        "(ex.: convocação para Prova Objetiva do cargo X, Edital Y). "
        "Cite só o nome e o código da pessoa buscada — NÃO copie a lista inteira. "
        "Não repita a pergunta ou frase buscada pelo usuário no início; vá direto ao ponto. "
        "Não invente números, datas, nomes, cargos ou atos. "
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
        "max_tokens": 260,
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
            "User-Agent": "OficioClaro/1.0",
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
    radius: int = 2,
) -> dict[str, Any]:
    # radius=2 ajuda a achar o título do edital/cargo nas páginas anteriores.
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
            # Nota: normalize() remove acentos ("página" -> "pagina").
            purpose_ok = any(
                token in norm_sum
                for token in (
                    "inscri",
                    "matricula",
                    "prova",
                    "concurso",
                    "cargo",
                    "convoca",
                    "decreto",
                    "portaria",
                    "edital",
                    "lei",
                    "institui",
                    "estabelece",
                    "altera",
                    "nomeia",
                    "exonera",
                    "autoriza",
                    "dispoe",
                )
            )
            mentions_page = "pagina" in norm_sum or f"p. {hit_page}" in norm_sum
            mentions_anchor = any(
                token_in_text(a, norm_sum) or a in norm_sum for a in anchors if a
            )
            if (mentions_anchor and (purpose_ok or mentions_page)) or (
                mentions_page and purpose_ok
            ):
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
