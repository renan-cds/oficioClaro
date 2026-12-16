"""Busca no portal oficial do DOM PMB (paridade de listagem, R$ 0)."""

from __future__ import annotations

import re
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import httpx

from backend.ingestion.dom_listing import PORTAL_HOST
from backend.ingestion.metadata import MetadataParseError, parse_do_filename

DOM_URL = f"{PORTAL_HOST}/juridico/diariooficial.aspx"

MODE_WORD = "rbPesquisaPalavra"
MODE_EXACT = "rbPesquisaFrase"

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
_RADIO_INPUT_RE = re.compile(
    r"<input\b[^>]*\btype=['\"]?radio['\"]?[^>]*>",
    re.IGNORECASE,
)
_LABEL_DATE_RE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_LABEL_EDITION_RE = re.compile(
    r"\bDO\s*(?:n[ºo°\.]*\s*)?(\d[\d.]*)\b",
    re.IGNORECASE,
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


def _resolve_mode_value(html: str, requested_mode: str) -> str:
    """Resolve o valor do radio `grpPesquisaTipo` a partir do HTML inicial."""
    values: list[str] = []
    for tag in _RADIO_INPUT_RE.findall(html or ""):
        name_m = re.search(r'\bname=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        id_m = re.search(r'\bid=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        val_m = re.search(r'\bvalue=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        name_val = name_m.group(1) if name_m else ""
        id_val = id_m.group(1) if id_m else ""
        if "grpPesquisaTipo" not in name_val and "rbPesquisa" not in id_val:
            continue
        if val_m:
            values.append(val_m.group(1))
    if not values:
        return requested_mode
    if requested_mode in values:
        return requested_mode
    req_low = requested_mode.lower()
    if "frase" in req_low or "exat" in req_low:
        for val in values:
            low = val.lower()
            if "frase" in low or "exat" in low:
                return val
    if "palavra" in req_low:
        for val in values:
            if "palavra" in val.lower():
                return val
    return requested_mode


def extract_pdf_url_metadata(url: str, label: str = "") -> dict[str, Any]:
    """Extrai document_id, publication_date, edition e edition_label da URL (ou label)."""
    clean = (url or "").split("#")[0].split("?")[0]
    path = unquote(urlparse(clean).path)
    filename = Path(path).name
    if filename:
        try:
            parsed = parse_do_filename(filename)
            return {
                "document_id": parsed.document_id,
                "publication_date": parsed.publication_date,
                "edition": parsed.edition,
                "edition_label": parsed.edition_label,
            }
        except MetadataParseError:
            pass

    pub_date: str | None = None
    edition: int | None = None
    if label:
        dm = _LABEL_DATE_RE.search(label)
        if dm:
            pub_date = f"{dm.group(3)}-{dm.group(2)}-{dm.group(1)}"
        em = _LABEL_EDITION_RE.search(label)
        if em:
            digits = em.group(1).replace(".", "")
            if digits.isdigit():
                edition = int(digits)
    return {
        "document_id": None,
        "publication_date": pub_date,
        "edition": edition,
        "edition_label": None,
    }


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
    meta = extract_pdf_url_metadata(url, label=label)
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
        "document_id": meta["document_id"],
        "publication_date": meta["publication_date"],
        "edition": meta["edition"],
        "edition_label": meta["edition_label"],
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
        meta = extract_pdf_url_metadata(url, label=hit.get("title") or "")
        doc_id = hit.get("document_id") or meta["document_id"]
        pub_date = hit.get("publication_date") or meta["publication_date"]
        edition = hit.get("edition") if hit.get("edition") is not None else meta["edition"]
        edition_label = (
            hit.get("edition_label")
            if hit.get("edition_label") is not None
            else meta["edition_label"]
        )
        out.append(
            {
                "chunk_id": f"pmb|{rank}|{url}",
                "document_id": doc_id,
                "municipality": municipality,
                "edition": edition,
                "edition_label": edition_label,
                "publication_date": pub_date,
                "page_number": hit.get("page_number"),
                "text": hit.get("excerpt") or hit.get("title") or "",
                "source_url": url,
                "extraction_method": hit.get("source") or "pmb_portal",
                "act_type": "pmb_hit",
                "act_number": None,
                "department": None,
                "metadata_confidence": "high",
                "publication_type": "DO",
                "page_count": None,
                "score": float(hit.get("score") or 100.0),
                "pdf_url": url,
                "title": hit.get("title"),
                "enriched": hit.get("enriched"),
                "section_id": hit.get("section_id"),
                "matched_queries": hit.get("matched_queries"),
            }
        )
    return out


def search_pmb_portal(
    term: str,
    *,
    mode: str = MODE_WORD,
    timeout: float = 55.0,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """
    Replica POST do formulário oficial. Usa build_pmb_client() (proxy BR se configurado).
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
        resolved_mode = _resolve_mode_value(first.text, mode)
        payload = _viewstate_fields(first.text)
        payload[FIELD_SEARCH] = term.strip()
        payload[FIELD_BTN] = "Pesquisar"
        payload[FIELD_MODE] = resolved_mode
        second = http.post(DOM_URL, data=payload)
        second.raise_for_status()
        hits = parse_pmb_result_html(second.text, term=term)
        expected = None
        if hits and hits[0].get("portal_expected_count") is not None:
            expected = hits[0]["portal_expected_count"]
        return {
            "status": "ok" if hits else "empty",
            "term": term,
            "mode": resolved_mode,
            "hit_count": len(hits),
            "portal_expected_count": expected,
            "hits": hits,
            "portal_url": DOM_URL,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "unavailable",
            "term": term,
            "mode": mode,
            "hit_count": 0,
            "hits": [],
            "portal_url": DOM_URL,
            "error": str(exc),
        }
    finally:
        if owns:
            http.close()


def search_pmb_multi(
    terms: list[str],
    *,
    modes: tuple[str, ...] = (MODE_WORD, MODE_EXACT),
    timeout: float = 25.0,
    max_terms: int = 4,
    max_hits: int = 80,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """
    Executa múltiplas consultas no portal PMB (palavra e frase exata) e deduplica hits.
    """
    clean_terms: list[str] = []
    seen_terms: set[str] = set()
    for raw in terms:
        t = re.sub(r"\s+", " ", (raw or "").strip())
        if not t:
            continue
        key = t.lower()
        if key in seen_terms:
            continue
        seen_terms.add(key)
        clean_terms.append(t)
        if len(clean_terms) >= max_terms:
            break

    active_modes = tuple(dict.fromkeys(modes)) or (MODE_WORD,)
    if not clean_terms:
        return {
            "status": "empty",
            "terms": [],
            "modes": list(active_modes),
            "hit_count": 0,
            "hits": [],
            "queries_run": [],
            "errors": [],
            "portal_url": DOM_URL,
        }

    owns = client is None
    if client is None:
        from backend.ingestion.pmb_proxy import build_pmb_client

        http = build_pmb_client(timeout=timeout, follow_redirects=True)
    else:
        http = client

    by_url: dict[str, dict[str, Any]] = {}
    ordered_keys: list[str] = []
    queries_run: list[dict[str, Any]] = []
    errors: list[str] = []
    aborted = False

    try:
        for term in clean_terms:
            if aborted:
                break
            word_count = len(term.split())
            term_modes: list[str] = []
            if MODE_WORD in active_modes:
                term_modes.append(MODE_WORD)
            if MODE_EXACT in active_modes and (word_count >= 2 or not term_modes):
                term_modes.append(MODE_EXACT)
            for extra in active_modes:
                if extra not in term_modes and extra not in (MODE_WORD, MODE_EXACT):
                    term_modes.append(extra)

            for mode_val in term_modes:
                res = search_pmb_portal(
                    term,
                    mode=mode_val,
                    timeout=timeout,
                    client=http,
                )
                queries_run.append(
                    {
                        "term": term,
                        "mode": res.get("mode") or mode_val,
                        "status": res.get("status"),
                        "hit_count": int(res.get("hit_count") or 0),
                    }
                )
                if res.get("status") == "unavailable":
                    if res.get("error"):
                        errors.append(str(res["error"]))
                    aborted = True
                    break
                label_q = f"{term} [{mode_val}]"
                for hit in res.get("hits") or []:
                    base_url = (hit.get("source_url") or "").split("#")[0]
                    if not base_url:
                        continue
                    if base_url not in by_url:
                        row = dict(hit)
                        row["matched_queries"] = [label_q]
                        by_url[base_url] = row
                        ordered_keys.append(base_url)
                    else:
                        existing = by_url[base_url]
                        matched = list(existing.get("matched_queries") or [])
                        if label_q not in matched:
                            matched.append(label_q)
                        existing["matched_queries"] = matched
                        if len(hit.get("excerpt") or "") > len(
                            existing.get("excerpt") or ""
                        ):
                            existing["excerpt"] = hit["excerpt"]
                        if (
                            existing.get("page_number") is None
                            and hit.get("page_number") is not None
                        ):
                            existing["page_number"] = hit["page_number"]
                            existing["source_url"] = hit["source_url"]
                        for field in (
                            "document_id",
                            "publication_date",
                            "edition",
                            "edition_label",
                        ):
                            if existing.get(field) is None and hit.get(field) is not None:
                                existing[field] = hit[field]
    finally:
        if owns:
            http.close()

    hits = [by_url[k] for k in ordered_keys][:max_hits]
    if hits:
        status = "ok"
    elif errors:
        status = "unavailable"
    else:
        status = "empty"

    return {
        "status": status,
        "terms": clean_terms,
        "modes": list(active_modes),
        "hit_count": len(hits),
        "hits": hits,
        "queries_run": queries_run,
        "errors": errors,
        "portal_url": DOM_URL,
    }