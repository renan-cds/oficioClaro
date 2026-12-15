"""Formata atos para listagem estilo app mobile (título, categoria, datas, trecho)."""

from __future__ import annotations

import re
from typing import Any

from backend.api.pdf_urls import download_url, local_pdf_path, viewer_url
from backend.ingestion.metadata import format_edition_display

_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_BR_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
_DOC_DATE_RE = re.compile(r"dom_(\d{4})(\d{2})(\d{2})_", re.IGNORECASE)


def format_date_br(raw: str | None) -> str | None:
    """Formata data ISO (YYYY-MM-DD) para o padrão brasileiro dd/mm/aaaa."""
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    m = _ISO_DATE_RE.match(text)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    if _BR_DATE_RE.match(text):
        return text
    return text


def _iso_date_key(item: dict[str, Any]) -> str:
    raw = str(item.get("publication_date") or "").strip()
    m = _ISO_DATE_RE.match(raw)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    mb = _BR_DATE_RE.match(raw)
    if mb:
        return f"{mb.group(3)}-{mb.group(2)}-{mb.group(1)}"
    doc_id = str(item.get("document_id") or "")
    md = _DOC_DATE_RE.search(doc_id)
    if md:
        return f"{md.group(1)}-{md.group(2)}-{md.group(3)}"
    return ""


def sort_acts_newest_first(acts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ordena resultados por data de publicação decrescente (mais recentes primeiro)."""

    def _key(act: dict[str, Any]) -> tuple[int, str, int, int]:
        iso = _iso_date_key(act)
        has_date = 1 if iso else 0
        raw_ed = act.get("edition")
        edition_num = int(raw_ed) if isinstance(raw_ed, int) or (isinstance(raw_ed, str) and raw_ed.isdigit()) else -1
        raw_page = act.get("page_number")
        page_num = int(raw_page) if isinstance(raw_page, int) or (isinstance(raw_page, str) and raw_page.isdigit()) else 999999
        return (has_date, iso, edition_num, -page_num)

    return sorted(acts, key=_key, reverse=True)


def _valid_act_number(number: str) -> bool:
    """Rejeita números mal extraídos como './2024' ou '-/2025' sem dígitos antes da barra."""
    cleaned = (number or "").strip()
    if not cleaned:
        return False
    head = cleaned.split("/", 1)[0]
    return bool(re.search(r"\d", head))


def dedupe_republished_acts(acts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove republicações idênticas em dias seguidos, mantendo a edição mais recente."""
    seen_fingerprints: set[str] = set()
    out: list[dict[str, Any]] = []
    for act in acts:
        raw_snip = str(act.get("excerpt") or act.get("title") or "").strip()
        norm_snip = re.sub(r"\W+", " ", raw_snip.lower()).strip()
        # Só deduplica quando há trecho suficientemente específico (>= 55 chars).
        if len(norm_snip) >= 55:
            fp = norm_snip[:110]
            if fp in seen_fingerprints:
                continue
            seen_fingerprints.add(fp)
        out.append(act)
    return out


def act_to_result_card(act: dict[str, Any]) -> dict[str, Any]:
    act_type = (act.get("act_type") or "Publicação").strip()
    raw_number = (act.get("act_number") or "").strip()
    number = raw_number if _valid_act_number(raw_number) else ""
    if act_type == "pmb_hit" and (act.get("title") or "").strip():
        title = str(act.get("title")).strip()
        act_type = "Publicação"
    elif number:
        title = f"{act_type} nº {number}"
    else:
        title = act_type or (act.get("title") or "").strip()
    if not title:
        title = "Ato no Diário Oficial"

    page = act.get("page_number")
    page_count = act.get("page_count")
    if page is not None and page_count:
        page_label = f"p. {page}–{min(int(page) + 2, int(page_count))}"
    elif page is not None:
        page_label = f"p. {page}"
    else:
        page_label = ""

    edition_display = format_edition_display(
        act.get("edition"),
        act.get("edition_label"),
    )

    snippet = (act.get("excerpt") or act.get("title") or "").strip()
    # Trecho já vem centrado na query; só corta o excesso sem empurrar o nome
    # para fora das 2 linhas visíveis do card (~180–220 chars).
    card_limit = 220
    if len(snippet) > card_limit:
        # Mantém o início (onde está a âncora) — não o meio genérico.
        core = snippet
        if core.startswith("…"):
            core = core[1:]
        snippet = ("…" if snippet.startswith("…") else "") + core[: card_limit - 1].rstrip() + "…"

    doc_id = act.get("document_id")
    official_page = act.get("source_url")
    official_base = official_page.split("#")[0] if official_page else None
    page_num = act.get("page_number")
    mirrored = bool(doc_id and local_pdf_path(doc_id))
    provenance = act.get("provenance") or (
        "pmb"
        if act.get("mirror_source") == "pmb_portal" or act_type == "pmb_hit"
        else "local"
    )
    if act.get("enriched") or act.get("enrichment_source") == "local_extracted":
        badge = "Índice"
    elif provenance == "pmb":
        badge = "Oficial"
    else:
        badge = "Índice"
    pub_date = act.get("publication_date")
    return {
        "title": title,
        "category": act_type,
        "publication_date": pub_date,
        "publication_date_display": format_date_br(pub_date),
        "page_label": page_label,
        "edition_display": edition_display,
        "snippet": snippet,
        "source_url": official_page,
        "official_url": official_base,
        "viewer_url": viewer_url(
            document_id=doc_id, source_url=official_base, page_number=page_num
        ),
        "download_url": download_url(document_id=doc_id, source_url=official_base),
        "document_id": doc_id,
        "page_number": page,
        "pdf_mirrored": mirrored,
        "provenance": provenance,
        "source_badge": badge,
    }