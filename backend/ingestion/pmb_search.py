"""Busca no portal oficial do DOM PMB (paridade de listagem, R$ 0)."""

from __future__ import annotations

import re
from html import unescape
from typing import Any
from urllib.parse import urljoin

import httpx

from backend.ingestion.dom_listing import PORTAL_HOST

DOM_URL = f"{PORTAL_HOST}/juridico/diariooficial.aspx"

FIELD_SEARCH = (
    "ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$txtSearch"
)
FIELD_BTN = "ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$btnSearch"
FIELD_MODE = (
    "ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$grpPesquisaTipo"
)

RESULT_ITEM_RE = re.compile(
    r"<b>\s*(\d+)\.\)\s*"
    r"<a\s+href=['\"](?P<href>[^'\"]+\.pdf)['\"]>(?P<label>[^<]+)</a>\s*</b>"
    r"\s*<br\s*/?>\s*"
    r"(?P<body>.*?)(?=<br\s*/?>\s*<br|<b>\s*\d+\.\)|</p>|$)",
    re.IGNORECASE | re.DOTALL,
)
# Fallback: link PDF + label sem exigir corpo entre <br>
RESULT_ITEM_LOOSE_RE = re.compile(
    r"<b>\s*(\d+)\.\)\s*"
    r"<a\s+href=['\"](?P<href>[^'\"]+\.pdf)['\"]>(?P<label>[^<]+)</a>\s*</b>"
    r"(?P<body>.*?)(?=<b>\s*\d+\.\)|</div>|</td>|$)",
    re.IGNORECASE | re.DOTALL,
)
PAGE_IN_BODY_RE = re.compile(
    r"(?:p[aá]gina|pag\.?|p\.)\s*(\d{1,4})",
    re.IGNORECASE,
)
SUMMARY_RE = re.compile(
    r"resultSummary[^>]*>.*?Retornados\s+(\d+)\s+Resultados",
    re.IGNORECASE | re.DOTALL,
)


def _viewstate_fields(html: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, pat in (
        ("__VIEWSTATE", r'id="__VIEWSTATE"\s+value="([^"]*)"'),
        ("__VIEWSTATEGENERATOR", r'id="__VIEWSTATEGENERATOR"\s+value="([^"]*)"'),
        ("__EVENTVALIDATION", r'id="__EVENTVALIDATION"\s+value="([^"]*)"'),
    ):
        match = re.search(pat, html)
        if match:
            out[key] = match.group(1)
    return out


def excerpt_around_query(text: str, query: str, *, limit: int = 420) -> str:
    """Recorta o trecho em torno dos termos da busca (para cards legíveis)."""
    compact = _strip_tags(text)
    if len(compact) <= limit:
        return compact
    from backend.retrieval.pmb_augment import query_tokens

    tokens = query_tokens(query)
    lower = compact.lower()
    anchor = -1
    for token in tokens:
        pos = lower.find(token)
        if pos >= 0 and (anchor < 0 or pos < anchor):
            anchor = pos
    if anchor < 0:
        return compact[: limit - 1].rstrip() + "…"
    start = max(0, anchor - limit // 4)
    snippet = compact[start : start + limit].strip()
    if start > 0:
        snippet = "…" + snippet
    if start + limit < len(compact):
        snippet = snippet.rstrip() + "…"
    return snippet


def _strip_tags(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _hit_from_match(match: re.Match[str], *, term: str) -> dict[str, Any]:
    url = urljoin(PORTAL_HOST, match.group("href"))
    label = _strip_tags(match.group("label"))
    body = _strip_tags(match.group("body") or "")
    raw_excerpt = f"{label}. {body}" if body else label
    excerpt = excerpt_around_query(raw_excerpt, term)
    page_number = None
    page_match = PAGE_IN_BODY_RE.search(body)
    if page_match:
        page_number = int(page_match.group(1))
        if page_number and "#page=" not in url:
            url = f"{url}#page={page_number}"
    return {
        "source": "pmb_portal",
        "source_url": url,
        "title": label,
        "excerpt": excerpt,
        "edition": None,
        "edition_label": label,
        "page_number": page_number,
        "rank": int(match.group(1)),
        "provenance": "pmb",
    }


def parse_pmb_result_html(html: str, *, term: str) -> list[dict[str, Any]]:
    """Extrai hits com link PDF a partir da página de resultados (parser v2)."""
    hits: list[dict[str, Any]] = []
    summary = SUMMARY_RE.search(html)
    expected = int(summary.group(1)) if summary else None

    for match in RESULT_ITEM_RE.finditer(html):
        hits.append(_hit_from_match(match, term=term))

    if not hits:
        for match in RESULT_ITEM_LOOSE_RE.finditer(html):
            hits.append(_hit_from_match(match, term=term))

    # Deduplica por URL
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for hit in hits:
        key = (hit.get("source_url") or "").split("#")[0]
        if key in seen:
            continue
        seen.add(key)
        unique.append(hit)

    if expected is not None:
        for hit in unique:
            hit["portal_expected_count"] = expected
    return unique


def pmb_hits_as_evidences(
    hits: list[dict[str, Any]],
    *,
    limit: int = 50,
    municipality: str = "Bauru",
) -> list[dict[str, Any]]:
    """Formato retrieval para merge em /api/search e resposta determinística."""
    out: list[dict[str, Any]] = []
    for hit in hits[:limit]:
        url = hit.get("source_url") or ""
        rank = hit.get("rank") or len(out) + 1
        out.append(
            {
                "chunk_id": f"pmb|{rank}|{url}",
                "document_id": hit.get("document_id"),
                "municipality": municipality,
                "edition": hit.get("edition"),
                "edition_label": hit.get("edition_label"),
                "publication_date": None,
                "page_number": hit.get("page_number"),
                "text": hit.get("excerpt") or hit.get("title") or "",
                "source_url": url,
                "extraction_method": "pmb_portal",
                "act_type": "pmb_hit",
                "act_number": None,
                "department": None,
                "metadata_confidence": "high",
                "publication_type": "DO",
                "page_count": None,
                "score": 100.0,
                "pdf_url": url,
                "title": hit.get("title"),
                "enriched": hit.get("enriched"),
            }
        )
    return out


def search_pmb_portal(
    term: str,
    *,
    mode: str = "rbPesquisaPalavra",
    timeout: float = 55.0,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """
    Replica POST do formulário oficial. Deve rodar de rede que alcança a PMB (ex.: Fly gru).
    """
    owns = client is None
    if client is None:
        from backend.ingestion.pmb_proxy import build_pmb_client

        http = build_pmb_client(timeout=timeout, follow_redirects=True)
    else:
        http = client
    try:
        first = http.get(DOM_URL)
        first.raise_for_status()
        payload = _viewstate_fields(first.text)
        payload[FIELD_SEARCH] = term.strip()
        payload[FIELD_BTN] = "Pesquisar"
        payload[FIELD_MODE] = mode
        second = http.post(DOM_URL, data=payload)
        second.raise_for_status()
        hits = parse_pmb_result_html(second.text, term=term)
        expected = None
        if hits and hits[0].get("portal_expected_count") is not None:
            expected = hits[0]["portal_expected_count"]
        return {
            "status": "ok" if hits else "empty",
            "term": term,
            "hit_count": len(hits),
            "portal_expected_count": expected,
            "hits": hits,
            "portal_url": DOM_URL,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "unavailable",
            "term": term,
            "hit_count": 0,
            "hits": [],
            "portal_url": DOM_URL,
            "error": str(exc),
        }
    finally:
        if owns:
            http.close()