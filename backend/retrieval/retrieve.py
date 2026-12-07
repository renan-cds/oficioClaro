"""Retrieval unificado — search, locate e orchestrator."""

from __future__ import annotations

import time
from typing import Any

from backend.ingestion.pmb_search import pmb_hits_as_evidences, search_pmb_portal
from backend.retrieval.hybrid_search import search_hybrid
from backend.retrieval.locate import locate_as_evidences
from backend.retrieval.match_policy import (
    POLICY_NAME,
    normalize,
    text_matches_policy,
)
from backend.retrieval.pmb_augment import pmb_search_enabled, rank_pmb_hits
from backend.retrieval.query_parse import effective_search_limit, parse_query_filters
from backend.retrieval.query_router import QueryKind, QueryPlan, classify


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


def retrieve(
    question: str,
    *,
    limit: int = 10,
    fast_search: bool = True,
    municipality: str | None = "Bauru",
    edition: int | None = None,
    year: str | None = None,
    plan: QueryPlan | None = None,
) -> dict[str, Any]:
    """
    Retorna evidências + metadados de fonte.

    keys: evidences, sources_used, match_policy, kind, pmb_raw_count,
          pmb_after_filter, duration_ms, refusal_reason, local_hit_count
    """
    started = time.perf_counter()
    plan = plan or classify(question)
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
    refusal: str | None = None
    match_policy = plan.match_policy

    if plan.kind == QueryKind.PROTOCOL:
        local = locate_as_evidences(
            plan.query, limit=search_limit, municipality=muni
        )
    else:
        local = search_hybrid(
            parsed["query"],
            limit=search_limit,
            fast_search=fast_search,
            relax_score_gap=False,
            **search_filters,
        )
    if local:
        sources_used.append("local_index")

    # Protocolo: paridade PMB (listagem oficial sem filtro de sobrenome)
    if plan.kind == QueryKind.PROTOCOL and pmb_search_enabled():
        pmb_payload = search_pmb_portal(question.strip())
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
        elif pmb_payload.get("status") == "unavailable":
            refusal = "pmb_unavailable"
            evidences = _tag_provenance(local, "local")
        else:
            evidences = _tag_provenance(local, "local")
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
            pmb_payload = search_pmb_portal(question.strip())
            if pmb_payload.get("status") == "ok" and pmb_payload.get("hits"):
                raw_hits = pmb_payload["hits"]
                pmb_raw = len(raw_hits)
                ranked = rank_pmb_hits(question.strip(), raw_hits)
                pmb_filtered = len(ranked)
                sources_used = list(
                    dict.fromkeys([*sources_used, "pmb_portal"])
                )
                match_policy = POLICY_NAME
                if ranked:
                    pmb_cap = min(50, max(search_limit, limit, 20))
                    evidences = _tag_provenance(
                        pmb_hits_as_evidences(
                            ranked, limit=pmb_cap, municipality=muni
                        ),
                        "pmb",
                    )
                else:
                    evidences = []
                    refusal = "pmb_no_distinctive_match"
            elif pmb_payload.get("status") == "unavailable":
                refusal = "pmb_unavailable"
                evidences = _tag_provenance(local, "local")
            else:
                evidences = _tag_provenance(local, "local")
        else:
            evidences = _tag_provenance(local, "local")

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
        "duration_ms": duration_ms,
        "refusal_reason": refusal,
        "local_hit_count": len(local),
    }