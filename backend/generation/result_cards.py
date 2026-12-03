"""Formata atos para listagem estilo app mobile (título, categoria, datas, trecho)."""

from __future__ import annotations

from typing import Any

from backend.ingestion.metadata import format_edition_display


def act_to_result_card(act: dict[str, Any]) -> dict[str, Any]:
    act_type = (act.get("act_type") or "Publicação").strip()
    number = (act.get("act_number") or "").strip()
    title = " ".join(part for part in (act_type, number) if part)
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
    if len(snippet) > 220:
        snippet = snippet[:219].rstrip() + "…"

    return {
        "title": title,
        "category": act_type,
        "publication_date": act.get("publication_date"),
        "page_label": page_label,
        "edition_display": edition_display,
        "snippet": snippet,
        "source_url": act.get("source_url"),
        "document_id": act.get("document_id"),
        "page_number": page,
    }