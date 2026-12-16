"""Consulta ao vivo no portal oficial da PMB (DOM + seções de portal_seeds.json)."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from backend.api.url_allowlist import is_allowed_pdf_url
from backend.ingestion.pmb_proxy import PMB_HOSTS, build_pmb_client
from backend.ingestion.pmb_search import (
    MODE_EXACT,
    MODE_WORD,
    extract_pdf_url_metadata,
    search_pmb_multi,
)
from backend.paths import DATA_DIR
from backend.retrieval.match_policy import normalize, query_tokens

SEEDS_PATH = DATA_DIR / "catalog" / "portal_seeds.json"

_CACHE_LOCK = threading.Lock()
_SITE_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_MAX_ITEMS = 256

_A_TAG_RE = re.compile(
    r"<a\b[^>]*\bhref\s*=\s*['\"](?P<href>[^'\"]+)['\"][^>]*>(?P<label>.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_BR_DATE_RE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")

_LEGISLATION_RE = re.compile(
    r"\b(decreto|lei|norma|normativa|regra|regras|portaria|resoluc[aã]o|"
    r"tributo|iptu|seplan|financas|finan[cç]as|isenc[aã]o|aliquota|"
    r"aposentadoria|legislac[aã]o|urbano|zoneamento)\b",
    re.IGNORECASE,
)
_CONTRACT_RE = re.compile(
    r"\b(contrato|contratos|convenio|conv[eê]nio|licitac[aã]o|"
    r"pregao|preg[aã]o|dispensa|inexigibilidade|aditivo|ata)\b",
    re.IGNORECASE,
)
_CONCURSO_SAUDE_RE = re.compile(
    r"\b(concurso|edital|seletivo|homologac[aã]o|classificac[aã]o|"
    r"acs|ace|sms|ubs|usf|upa|esf|cta|caps|samu|saude|sa[uú]de|"
    r"agente\s+comunit[aá]rio|servidor|nomeac[aã]o|posse|exonerac[aã]o|"
    r"santa\s+edwirges|sta\.?\s+edwirges)\b",
    re.IGNORECASE,
)


def site_cache_ttl() -> float:
    raw = (os.getenv("OFICIO_PMB_SITE_CACHE_TTL_S") or "600").strip()
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 600.0


def clear_site_search_cache() -> None:
    with _CACHE_LOCK:
        _SITE_CACHE.clear()


def _cache_get(key: str) -> Any | None:
    ttl = site_cache_ttl()
    if ttl <= 0:
        return None
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _SITE_CACHE.get(key)
        if not entry:
            return None
        ts, value = entry
        if now - ts > ttl:
            _SITE_CACHE.pop(key, None)
            return None
        return value


def _cache_set(key: str, value: Any) -> None:
    ttl = site_cache_ttl()
    if ttl <= 0:
        return
    now = time.monotonic()
    with _CACHE_LOCK:
        if len(_SITE_CACHE) >= _CACHE_MAX_ITEMS:
            oldest_key = min(_SITE_CACHE.items(), key=lambda kv: kv[1][0])[0]
            _SITE_CACHE.pop(oldest_key, None)
        _SITE_CACHE[key] = (now, value)


def _strip_tags(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


def load_portal_seeds(path: Path | None = None) -> dict[str, Any]:
    target = path or SEEDS_PATH
    if not target.is_file():
        return {"scopes": []}
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"scopes": []}


def select_relevant_sections(
    query: str,
    intent: str | None = None,
    *,
    include_all: bool = False,
    seeds_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Seleciona seções mapeadas em portal_seeds.json relevantes à consulta."""
    seeds = load_portal_seeds(seeds_path)
    scopes = list(seeds.get("scopes") or [])
    eligible = [
        s
        for s in scopes
        if s.get("id") != "do_diario_oficial"
        and s.get("oficio_claro") not in ("ignore", "discovery_only")
        and (s.get("entry_urls") or [])
    ]
    if include_all:
        return eligible

    norm_q = normalize(query)
    wanted_ids: list[str] = []

    if _CONCURSO_SAUDE_RE.search(query or "") or _CONCURSO_SAUDE_RE.search(norm_q) or intent == "temporal_roster":
        wanted_ids.extend(["administracao_concursos", "saude_portal"])
    if _LEGISLATION_RE.search(query or "") or _LEGISLATION_RE.search(norm_q) or intent == "normative_lookup":
        wanted_ids.extend(["seplan_legislacoes", "financas_legislacoes"])
    if _CONTRACT_RE.search(query or "") or _CONTRACT_RE.search(norm_q):
        wanted_ids.append("juridico_contratos")

    if not wanted_ids:
        return []

    wanted_set = set(wanted_ids)
    selected = [s for s in eligible if s.get("id") in wanted_set]
    selected.sort(
        key=lambda s: wanted_ids.index(s["id"]) if s["id"] in wanted_ids else 999
    )
    return selected


def parse_section_links(
    html: str,
    *,
    base_url: str,
    scope_id: str,
    query: str,
    max_items: int = 25,
) -> list[dict[str, Any]]:
    """Extrai links PDF relevantes de uma página de seção da PMB."""
    if not html:
        return []

    q_tokens = query_tokens(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    seen_urls: set[str] = set()

    for match in _A_TAG_RE.finditer(html):
        href = (match.group("href") or "").strip()
        if ".pdf" not in href.lower():
            continue
        if "/arquivos/scripts_web/" in href.lower():
            continue
        full_url = urljoin(base_url, href)
        clean_url = full_url.split("#")[0].split("?")[0]
        host = (urlparse(clean_url).hostname or "").lower()
        if host not in PMB_HOSTS or not is_allowed_pdf_url(clean_url, resolve_dns=False):
            continue
        if clean_url in seen_urls:
            continue
        seen_urls.add(clean_url)

        label = _strip_tags(match.group("label"))
        ctx_start = max(0, match.start() - 180)
        ctx_end = min(len(html), match.end() + 260)
        context = _strip_tags(html[ctx_start:ctx_end])
        combined = f"{label}. {context}" if context and context != label else label
        norm_blob = normalize(f"{combined} {clean_url}")

        hits_count = sum(1 for tok in q_tokens if tok in norm_blob)
        if q_tokens and hits_count == 0:
            continue

        meta = extract_pdf_url_metadata(clean_url, label=combined)
        pub_date = meta["publication_date"]
        if not pub_date:
            dm = _BR_DATE_RE.search(combined)
            if dm:
                pub_date = f"{dm.group(3)}-{dm.group(2)}-{dm.group(1)}"

        title = label or Path(urlparse(clean_url).path).name
        excerpt = combined[:420].rstrip() + ("…" if len(combined) > 420 else "")
        score = float(hits_count * 20.0 + (5.0 if pub_date else 0.0))

        scored.append(
            (
                score,
                {
                    "source": f"pmb_site:{scope_id}",
                    "section_id": scope_id,
                    "source_url": clean_url,
                    "title": title,
                    "excerpt": excerpt,
                    "document_id": meta["document_id"],
                    "publication_date": pub_date,
                    "edition": meta["edition"],
                    "edition_label": meta["edition_label"],
                    "page_number": None,
                    "rank": len(scored) + 1,
                    "score": score,
                    "provenance": "pmb",
                },
            )
        )

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [row for _, row in scored[:max_items]]


def search_pmb_section(
    entry_url: str,
    query: str,
    *,
    scope_id: str,
    timeout: float = 10.0,
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Busca links PDF numa seção mapeada usando build_pmb_client() e cache TTL."""
    cache_key = f"html:{entry_url}"
    html = _cache_get(cache_key)
    if html is None:
        owns = client is None
        http = client or build_pmb_client(timeout=timeout, follow_redirects=True)
        try:
            resp = http.get(entry_url)
            resp.raise_for_status()
            html = resp.text
            _cache_set(cache_key, html)
        finally:
            if owns:
                http.close()

    return parse_section_links(
        html or "",
        base_url=entry_url,
        scope_id=scope_id,
        query=query,
    )


def search_pmb_site(
    terms: list[str],
    *,
    intent: str | None = None,
    include_dom: bool = True,
    include_sections: bool = True,
    timeout: float = 12.0,
    budget_s: float = 15.0,
    max_hits: int = 60,
    client: httpx.Client | None = None,
    seeds_path: Path | None = None,
) -> dict[str, Any]:
    """
    Pesquisa ao vivo no portal PMB combinando DOM (palavra + frase exata) e seções
    mapeadas em portal_seeds.json, com cache TTL e orçamento de tempo.
    """
    started = time.monotonic()
    clean_terms = [re.sub(r"\s+", " ", (t or "").strip()) for t in terms if (t or "").strip()]
    clean_terms = list(dict.fromkeys(clean_terms))
    if not clean_terms:
        return {
            "status": "empty",
            "dom_hits": [],
            "section_hits": [],
            "hits": [],
            "sections_checked": [],
            "cached": False,
            "errors": [],
        }

    owns = client is None
    http = client or build_pmb_client(timeout=timeout, follow_redirects=True)
    dom_hits: list[dict[str, Any]] = []
    section_hits: list[dict[str, Any]] = []
    sections_checked: list[str] = []
    errors: list[str] = []
    used_cache = False

    try:
        if include_dom:
            dom_key = f"dom:{'|'.join(t.lower() for t in clean_terms[:4])}"
            cached_dom = _cache_get(dom_key)
            if isinstance(cached_dom, dict):
                dom_hits = list(cached_dom.get("hits") or [])
                used_cache = True
            else:
                dom_res = search_pmb_multi(
                    clean_terms,
                    modes=(MODE_WORD, MODE_EXACT),
                    timeout=min(timeout, max(3.0, budget_s * 0.7)),
                    max_terms=3,
                    max_hits=max_hits,
                    client=http,
                )
                if dom_res.get("status") == "ok":
                    dom_hits = list(dom_res.get("hits") or [])
                    _cache_set(dom_key, {"hits": dom_hits})
                elif dom_res.get("errors"):
                    errors.extend(str(e) for e in dom_res["errors"])

        if include_sections and (time.monotonic() - started) < budget_s:
            combined_query = " ".join(clean_terms[:3])
            sections = select_relevant_sections(
                combined_query, intent=intent, seeds_path=seeds_path
            )
            for section in sections[:3]:
                if (time.monotonic() - started) >= budget_s:
                    break
                sid = str(section.get("id") or "")
                for url in (section.get("entry_urls") or [])[:1]:
                    sections_checked.append(sid)
                    try:
                        hits = search_pmb_section(
                            url,
                            combined_query,
                            scope_id=sid,
                            timeout=min(timeout, max(2.0, budget_s - (time.monotonic() - started))),
                            client=http,
                        )
                        section_hits.extend(hits)
                    except Exception as exc:  # noqa: BLE001
                        errors.append(f"{sid}: {exc}")
    finally:
        if owns:
            http.close()

    by_url: dict[str, dict[str, Any]] = {}
    ordered: list[str] = []
    for hit in [*dom_hits, *section_hits]:
        base = (hit.get("source_url") or "").split("#")[0]
        if not base:
            continue
        if base not in by_url:
            by_url[base] = dict(hit)
            ordered.append(base)
        else:
            existing = by_url[base]
            if len(hit.get("excerpt") or "") > len(existing.get("excerpt") or ""):
                existing["excerpt"] = hit["excerpt"]
            if existing.get("document_id") is None and hit.get("document_id"):
                existing["document_id"] = hit["document_id"]
            if existing.get("publication_date") is None and hit.get("publication_date"):
                existing["publication_date"] = hit["publication_date"]

    merged = [by_url[k] for k in ordered][:max_hits]
    if merged:
        status = "ok"
    elif errors and not dom_hits and not section_hits:
        status = "unavailable"
    else:
        status = "empty"

    return {
        "status": status,
        "dom_hits": dom_hits,
        "section_hits": section_hits,
        "hits": merged,
        "sections_checked": sections_checked,
        "cached": used_cache,
        "errors": errors,
    }
