"""Retrieval unificado — search, locate e orchestrator."""

from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from collections.abc import Callable
from typing import Any

from backend.ingestion.pmb_search import pmb_hits_as_evidences, search_pmb_portal
from backend.retrieval.hybrid_search import search_hybrid
from backend.retrieval.locate import locate_as_evidences
from backend.retrieval.local_mirror_scan import scan_extracted_for_query
from backend.retrieval.match_policy import (
    POLICY_NAME,
    distinctive_tokens,
    normalize,
    pick_portal_anchors,
    query_generic_tokens,
    score_hit,
    text_matches_policy,
)
from backend.retrieval.pmb_augment import pmb_search_enabled, rank_pmb_hits
from backend.retrieval.pmb_enrich import enrich_pmb_hits
from backend.retrieval.query_guard import assess_query_guard
from backend.retrieval.query_parse import effective_search_limit, parse_query_filters
from backend.retrieval.query_rewrite import rewrite_query
from backend.retrieval.query_router import QueryKind, QueryPlan, classify

logger = logging.getLogger(__name__)

StageCallback = Callable[[str, dict[str, Any] | None], None]


def _local_covers_phrase(question: str, evidences: list[dict[str, Any]]) -> bool:
    full = normalize(question)
    parts = full.split()
    if len(parts) < 2:
        return True
    if len(parts) >= 3:
        for item in evidences[:10]:
            text = normalize(item.get("text") or "")
            if text and full in text:
                return True
        return False
    for item in evidences[:10]:
        if text_matches_policy(question, item.get("text") or ""):
            return True
    return False


def _tag_provenance(items: list[dict[str, Any]], source: str) -> list[dict[str, Any]]:
    out = []
    for item in items:
        row = dict(item)
        row["provenance"] = source
        out.append(row)
    return out


def _local_strict_hits(
    question: str, evidences: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in evidences:
        text = item.get("text") or ""
        if not text_matches_policy(question, text, strict=True):
            continue
        row = dict(item)
        # Alinha score ao match_policy para não perder para o espelho (score 100).
        row["score"] = max(float(row.get("score") or 0.0), score_hit(question, text))
        out.append(row)
    return out


def _doc_key(item: dict[str, Any]) -> str:
    doc = (item.get("document_id") or "").strip()
    if doc:
        return doc
    url = (item.get("source_url") or item.get("pdf_url") or "").split("#")[0]
    return url or (item.get("chunk_id") or "") or str(id(item))


def _unique_doc_count(items: list[dict[str, Any]]) -> int:
    return len({_doc_key(item) for item in items if _doc_key(item)})


def _merge_evidences_by_doc(
    *groups: list[dict[str, Any]], limit: int
) -> list[dict[str, Any]]:
    """Une evidências preservando a 1ª ocorrência de cada documento."""
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            key = _doc_key(item)
            if not key or key in seen:
                continue
            seen.add(key)
            merged.append(item)
            if len(merged) >= limit:
                return merged
    return merged


def _mirror_hits_as_evidences(
    hits: list[dict[str, Any]], *, limit: int, municipality: str
) -> list[dict[str, Any]]:
    """Converte hits do espelho extraído no formato de evidência do retrieve."""
    from backend.ingestion.pmb_search import pmb_hits_as_evidences

    return pmb_hits_as_evidences(hits, limit=limit, municipality=municipality)


def _evidences_from_mirror(
    question: str,
    *,
    limit: int,
    municipality: str,
) -> list[dict[str, Any]]:
    mirror = scan_extracted_for_query(question, limit=limit)
    if not mirror:
        return []
    evidences = _tag_provenance(
        _mirror_hits_as_evidences(
            mirror, limit=limit, municipality=municipality
        ),
        "local",
    )
    for ev, hit in zip(evidences, mirror[: len(evidences)], strict=False):
        if hit.get("document_id"):
            ev["document_id"] = hit["document_id"]
        if hit.get("page_number") is not None:
            ev["page_number"] = hit["page_number"]
        if hit.get("text"):
            ev["text"] = hit["text"]
        ev["enriched"] = True
    return evidences


def _run_local_search(
    plan: QueryPlan,
    parsed: dict[str, Any],
    *,
    search_limit: int,
    fast_search: bool,
    search_filters: dict[str, Any],
    muni: str,
) -> list[dict[str, Any]]:
    if plan.kind == QueryKind.PROTOCOL:
        return locate_as_evidences(
            plan.query, limit=search_limit, municipality=muni
        )
    return search_hybrid(
        parsed["query"],
        limit=search_limit,
        fast_search=fast_search,
        relax_score_gap=False,
        **search_filters,
    )


def _parallel_local_and_pmb(
    question: str,
    plan: QueryPlan,
    parsed: dict[str, Any],
    *,
    search_limit: int,
    fast_search: bool,
    search_filters: dict[str, Any],
    muni: str,
    prefetch_pmb: bool,
    timeout_s: float,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """B5: local FTS/locate e portal PMB em paralelo quando prefetch_pmb."""
    pmb_payload: dict[str, Any] | None = None
    local: list[dict[str, Any]] = []
    wall = max(0.5, timeout_s)
    with ThreadPoolExecutor(max_workers=2) as pool:
        local_fut = pool.submit(
            _run_local_search,
            plan,
            parsed,
            search_limit=search_limit,
            fast_search=fast_search,
            search_filters=search_filters,
            muni=muni,
        )
        pmb_fut = (
            pool.submit(search_pmb_portal, question.strip())
            if prefetch_pmb
            else None
        )
        try:
            local = local_fut.result(timeout=wall) or []
        except FuturesTimeoutError:
            logger.warning("retrieve local_index timeout after %.2fs", wall)
            local = []
        if pmb_fut is not None:
            try:
                pmb_payload = pmb_fut.result(timeout=max(0.5, wall - 0.1))
            except FuturesTimeoutError:
                logger.warning("retrieve pmb_portal timeout after %.2fs", wall)
                pmb_payload = {"status": "unavailable"}
            except Exception:  # noqa: BLE001
                pmb_payload = {"status": "unavailable"}
    return local, pmb_payload


def retrieve(
    question: str,
    *,
    limit: int = 10,
    fast_search: bool = True,
    municipality: str | None = "Bauru",
    edition: int | None = None,
    year: str | None = None,
    plan: QueryPlan | None = None,
    on_stage: StageCallback | None = None,
) -> dict[str, Any]:
    """
    Retorna evidências + metadados de fonte.

    keys: evidences, sources_used, match_policy, kind, pmb_raw_count,
          pmb_after_filter, duration_ms, refusal_reason, local_hit_count,
          stages, enriched_count
    """
    stages: list[dict[str, Any]] = []

    def stage(name: str, detail: dict[str, Any] | None = None) -> None:
        entry = {"stage": name, "t_ms": int((time.perf_counter() - started) * 1000)}
        if detail:
            entry["detail"] = detail
        stages.append(entry)
        if on_stage:
            on_stage(name, detail)

    started = time.perf_counter()
    # B3: orçamento total — evita timeout HTTP de 60–90s no enrich.
    budget_s = float(os.getenv("OFICIO_RETRIEVE_BUDGET_S", "22"))
    deadline = started + budget_s

    def remaining() -> float:
        return deadline - time.perf_counter()

    original_question = (question or "").strip()
    guard = assess_query_guard(original_question)
    if guard.blocked:
        stage(
            "guard",
            {"reason": guard.refusal_reason, "status": guard.status},
        )
        duration_ms = int((time.perf_counter() - started) * 1000)
        return {
            "evidences": [],
            "local_evidences": [],
            "sources_used": [],
            "match_policy": POLICY_NAME,
            "kind": "guard",
            "plan_reason": guard.refusal_reason,
            "pmb_raw_count": 0,
            "pmb_after_filter": 0,
            "enriched_count": 0,
            "duration_ms": duration_ms,
            "refusal_reason": guard.refusal_reason,
            "local_hit_count": 0,
            "stages": stages,
            "query_original": original_question,
            "query_resolved": original_question,
            "rewrite_method": "identity",
            "guard_answer": guard.answer,
            "guard_status": guard.status,
            "guard_clarification": guard.clarification_prompt,
        }

    rewritten = rewrite_query(original_question)
    question = rewritten.query
    stage(
        "rewrite",
        {
            "method": rewritten.method,
            "changed": rewritten.changed,
            "query": question,
        },
    )

    plan = plan or classify(question)
    stage("classify", {"kind": plan.kind.value, "reason": plan.reason})
    parsed = parse_query_filters(
        question,
        {
            "municipality": municipality,
            "edition": edition,
            "year": year,
        },
    )
    search_limit = effective_search_limit(
        limit, is_protocol_number=plan.kind == QueryKind.PROTOCOL
    )
    search_filters = {
        k: parsed[k]
        for k in ("municipality", "edition", "year")
        if parsed.get(k) is not None
    }
    muni = search_filters.get("municipality") or "Bauru"

    sources_used: list[str] = []
    evidences: list[dict[str, Any]] = []
    pmb_raw = 0
    pmb_filtered = 0
    enriched_count = 0
    refusal: str | None = None
    match_policy = plan.match_policy
    prefetch_pmb = pmb_search_enabled() and (
        plan.kind == QueryKind.PROTOCOL or plan.prefer_pmb
    )
    pmb_payload_prefetch: dict[str, Any] | None = None

    stage("local_index")
    if prefetch_pmb:
        stage("pmb_portal")
        local, pmb_payload_prefetch = _parallel_local_and_pmb(
            question,
            plan,
            parsed,
            search_limit=search_limit,
            fast_search=fast_search,
            search_filters=search_filters,
            muni=muni,
            prefetch_pmb=True,
            timeout_s=min(remaining(), 20.0),
        )
    else:
        local = _run_local_search(
            plan,
            parsed,
            search_limit=search_limit,
            fast_search=fast_search,
            search_filters=search_filters,
            muni=muni,
        )
    if local:
        sources_used.append("local_index")
    stage("local_done", {"hits": len(local)})

    # Protocolo: paridade PMB
    if plan.kind == QueryKind.PROTOCOL and pmb_search_enabled():
        pmb_payload = pmb_payload_prefetch or search_pmb_portal(question.strip())
        if pmb_payload.get("status") == "ok" and pmb_payload.get("hits"):
            hits = pmb_payload["hits"]
            pmb_raw = len(hits)
            pmb_filtered = pmb_raw
            evidences = _tag_provenance(
                pmb_hits_as_evidences(
                    hits[: max(search_limit, 24)],
                    limit=max(search_limit, 24),
                    municipality=muni,
                ),
                "pmb",
            )
            sources_used = ["pmb_portal"] + (
                ["local_index"] if local else []
            )
            match_policy = "protocol_parity"
            stage("pmb_done", {"raw": pmb_raw})
        elif pmb_payload.get("status") == "unavailable":
            refusal = "pmb_unavailable"
            evidences = _tag_provenance(local, "local")
            stage("pmb_unavailable")
        else:
            evidences = _tag_provenance(local, "local")
            stage("pmb_empty")
    else:
        use_pmb = pmb_search_enabled() and (
            plan.prefer_pmb
            or not local
            or (
                plan.kind in {QueryKind.PHRASE, QueryKind.ACT_NUMBER}
                and not _local_covers_phrase(question, local)
            )
        )
        if use_pmb:
            if not prefetch_pmb:
                stage("pmb_portal")
            pmb_payload = pmb_payload_prefetch
            if pmb_payload is None:
                pmb_payload = search_pmb_portal(question.strip())
            if pmb_payload.get("status") == "ok" and pmb_payload.get("hits"):
                raw_hits = pmb_payload["hits"]
                pmb_raw = len(raw_hits)
                ranked = rank_pmb_hits(question.strip(), raw_hits)
                stage(
                    "pmb_filter",
                    {"raw": pmb_raw, "after_html_filter": len(ranked)},
                )
                target = min(50, max(search_limit, limit, 8))
                local_ok_early = _local_strict_hits(question, local)
                if not ranked:
                    # Índice FTS costuma cobrir só parte do espelho: completar
                    # com JSON extraído antes do enrich caro do portal.
                    if local_ok_early:
                        stage(
                            "local_strict_early",
                            {
                                "hits": len(local_ok_early),
                                "unique_docs": _unique_doc_count(
                                    local_ok_early
                                ),
                            },
                        )
                    stage("local_mirror_scan")
                    mirror_limit = (
                        min(target, 3)
                        if query_generic_tokens(question)
                        else target
                    )
                    mirror_ev = _evidences_from_mirror(
                        question.strip(),
                        limit=mirror_limit,
                        municipality=muni,
                    )
                    if mirror_ev:
                        sources_used.append("local_extracted")
                        enriched_count = max(enriched_count, len(mirror_ev))
                        stage(
                            "local_mirror_scan_done",
                            {"hits": len(mirror_ev)},
                        )
                    merged_local = _merge_evidences_by_doc(
                        _tag_provenance(local_ok_early, "local"),
                        mirror_ev,
                        limit=target,
                    )
                    # Espelho já confirmou (1 ato com exoneração OU várias
                    # citações do nome). Não cair no enrich/download — estoura
                    # timeout e apaga o que já tínhamos.
                    if merged_local:
                        duration_ms = int(
                            (time.perf_counter() - started) * 1000
                        )
                        stage(
                            "local_mirror_return",
                            {
                                "hits": len(merged_local),
                                "unique_docs": _unique_doc_count(merged_local),
                            },
                        )
                        return {
                            "evidences": merged_local,
                            "local_evidences": local,
                            "sources_used": list(
                                dict.fromkeys([*sources_used, "pmb_portal"])
                            ),
                            "match_policy": POLICY_NAME,
                            "kind": plan.kind.value,
                            "plan_reason": plan.reason,
                            "pmb_raw_count": pmb_raw,
                            "pmb_after_filter": 0,
                            "enriched_count": enriched_count,
                            "duration_ms": duration_ms,
                            "refusal_reason": None,
                            "local_hit_count": len(local),
                            "stages": stages,
                            "query_original": original_question,
                            "query_resolved": question,
                            "rewrite_method": rewritten.method,
                        }
                    if remaining() < 6:
                        stage(
                            "pmb_enrich_skip",
                            {"remaining_s": round(remaining(), 2)},
                        )
                        ranked = []
                    else:
                        stage("pmb_enrich")
                        ranked = enrich_pmb_hits(
                            question.strip(),
                            raw_hits,
                            max_scan=min(24, max(8, target)),
                            max_downloads=min(6, target),
                        )
                        # Âncoras: prenome / token incomum primeiro (não 'santos').
                        if not ranked and remaining() >= 5:
                            for anchor in pick_portal_anchors(question):
                                if remaining() < 4:
                                    break
                                stage("pmb_anchor", {"anchor": anchor})
                                alt = search_pmb_portal(anchor)
                                if alt.get("status") == "ok" and alt.get("hits"):
                                    ranked = enrich_pmb_hits(
                                        question.strip(),
                                        alt["hits"],
                                        max_scan=min(24, max(8, target)),
                                        max_downloads=min(6, target),
                                    )
                                    pmb_raw = max(pmb_raw, len(alt["hits"]))
                                    if ranked:
                                        break
                        enriched_count = max(
                            enriched_count,
                            sum(1 for h in ranked if h.get("enriched")),
                        )
                        stage(
                            "pmb_enrich_done",
                            {"kept": len(ranked), "enriched": enriched_count},
                        )
                pmb_filtered = len(ranked)
                sources_used = list(
                    dict.fromkeys([*sources_used, "pmb_portal"])
                )
                if enriched_count:
                    sources_used.append("local_enrich")
                match_policy = POLICY_NAME
                if ranked:
                    # Pós-filtro duro: trecho final precisa casar a política.
                    ranked = [
                        h
                        for h in ranked
                        if text_matches_policy(
                            question.strip(),
                            f"{h.get('excerpt') or ''} {h.get('title') or ''}",
                            strict=True,
                        )
                    ]
                    pmb_filtered = len(ranked)
                if ranked:
                    pmb_cap = min(50, max(search_limit, limit, 20))
                    pmb_ev = _tag_provenance(
                        pmb_hits_as_evidences(
                            ranked, limit=pmb_cap, municipality=muni
                        ),
                        "pmb",
                    )
                    # preservar document_id/página do enrich
                    for ev, hit in zip(
                        pmb_ev, ranked[: len(pmb_ev)], strict=False
                    ):
                        if hit.get("document_id"):
                            ev["document_id"] = hit["document_id"]
                        if hit.get("page_number") is not None:
                            ev["page_number"] = hit["page_number"]
                        if hit.get("enriched"):
                            ev["enriched"] = True
                    # Une portal + o que o espelho já tinha (várias citações).
                    base_local = evidences or _tag_provenance(
                        local_ok_early, "local"
                    )
                    if not any(
                        s.get("stage") == "local_mirror_scan_done"
                        for s in stages
                    ):
                        stage("local_mirror_scan")
                        extra_mirror = _evidences_from_mirror(
                            question.strip(),
                            limit=target,
                            municipality=muni,
                        )
                        if extra_mirror:
                            sources_used.append("local_extracted")
                            enriched_count = max(
                                enriched_count, len(extra_mirror)
                            )
                            stage(
                                "local_mirror_scan_done",
                                {"hits": len(extra_mirror)},
                            )
                            base_local = _merge_evidences_by_doc(
                                base_local, extra_mirror, limit=target
                            )
                    evidences = _merge_evidences_by_doc(
                        base_local, pmb_ev, limit=pmb_cap
                    )
                    refusal = None
                else:
                    # Portal sem match útil → local estrito + espelho extraído.
                    local_ok = local_ok_early or _local_strict_hits(
                        question, local
                    )
                    if local_ok:
                        stage(
                            "local_strict_fallback",
                            {"hits": len(local_ok)},
                        )
                    if not any(
                        s.get("stage") == "local_mirror_scan_done"
                        for s in stages
                    ):
                        stage("local_mirror_scan")
                        mirror_ev = _evidences_from_mirror(
                            question.strip(),
                            limit=target,
                            municipality=muni,
                        )
                        if mirror_ev:
                            sources_used.append("local_extracted")
                            enriched_count = max(
                                enriched_count, len(mirror_ev)
                            )
                            stage(
                                "local_mirror_scan_done",
                                {"hits": len(mirror_ev)},
                            )
                    else:
                        mirror_ev = []
                    evidences = _merge_evidences_by_doc(
                        _tag_provenance(local_ok, "local"),
                        mirror_ev,
                        evidences,
                        limit=target,
                    )
                    if evidences:
                        refusal = None
                        match_policy = POLICY_NAME
                    elif local:
                        # Portal/enrich falhou, mas o FTS local ainda pode
                        # casar o nome (ex.: chat “diga mais publico Nome”).
                        soft_local = local_ok or _local_strict_hits(
                            question, local
                        )
                        if soft_local:
                            evidences = _tag_provenance(soft_local, "local")
                            refusal = None
                            match_policy = POLICY_NAME
                            stage(
                                "local_strict_soft_return",
                                {
                                    "hits": len(soft_local),
                                    "unique_docs": _unique_doc_count(
                                        soft_local
                                    ),
                                },
                            )
                        else:
                            evidences = []
                            refusal = "pmb_no_distinctive_match"
                    else:
                        evidences = []
                        refusal = "pmb_no_distinctive_match"
                logger.info(
                    "retrieve phrase q=%r raw=%s filtered=%s enriched=%s ms=%s",
                    question[:80],
                    pmb_raw,
                    pmb_filtered,
                    enriched_count,
                    int((time.perf_counter() - started) * 1000),
                )
            elif pmb_payload.get("status") == "unavailable":
                refusal = "pmb_unavailable"
                evidences = _tag_provenance(local, "local")
                stage("pmb_unavailable")
            else:
                evidences = _tag_provenance(local, "local")
                stage("pmb_empty")
        else:
            evidences = _tag_provenance(local, "local")
            stage("skip_pmb")

    stage("done", {"acts": len(evidences)})
    duration_ms = int((time.perf_counter() - started) * 1000)
    return {
        "evidences": evidences,
        "local_evidences": local,
        "sources_used": sources_used,
        "match_policy": match_policy,
        "kind": plan.kind.value,
        "plan_reason": plan.reason,
        "pmb_raw_count": pmb_raw,
        "pmb_after_filter": pmb_filtered,
        "enriched_count": enriched_count,
        "duration_ms": duration_ms,
        "refusal_reason": refusal,
        "local_hit_count": len(local),
        "stages": stages,
        "query_original": original_question,
        "query_resolved": question,
        "rewrite_method": rewritten.method,
    }