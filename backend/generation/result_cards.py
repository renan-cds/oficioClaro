"""Formata atos para listagem estilo app mobile (título, categoria, datas, trecho)."""

from __future__ import annotations

from typing import Any

from backend.api.pdf_urls import download_url, local_pdf_path, viewer_url
from backend.ingestion.metadata import format_edition_display


def act_to_result_card(act: dict[str, Any]) -> dict[str, Any]:
    act_type = (act.get("act_type") or "Publicação").strip()
    number = (act.get("act_number") or "").strip()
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
        badge = "Espelho"
    elif provenance == "pmb":
        badge = "Portal"
    else:
        badge = "Espelho"
    return {
        "title": title,
        "category": act_type,
        "publication_date": act.get("publication_date"),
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