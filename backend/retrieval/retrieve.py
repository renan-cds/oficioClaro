"""Retrieval unificado — search, locate e orchestrator."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from backend.ingestion.pmb_search import pmb_hits_as_evidences, search_pmb_portal
from backend.retrieval.hybrid_search import search_hybrid
from backend.retrieval.locate import locate_as_evidences
from backend.retrieval.match_policy import (
    POLICY_NAME,
    distinctive_tokens,
    normalize,
    text_matches_policy,
)
from backend.retrieval.pmb_augment import pmb_search_enabled, rank_pmb_hits
from backend.retrieval.pmb_enrich import enrich_pmb_hits
from backend.retrieval.query_parse import effective_search_limit, parse_query_filters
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

    stage("local_index")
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
    stage("local_done", {"hits": len(local)})

    # Protocolo: paridade PMB
    if plan.kind == QueryKind.PROTOCOL and pmb_search_enabled():
        stage("pmb_portal")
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
            stage("pmb_portal")
            pmb_payload = search_pmb_portal(question.strip())
            if pmb_payload.get("status") == "ok" and pmb_payload.get("hits"):
                raw_hits = pmb_payload["hits"]
                pmb_raw = len(raw_hits)
                ranked = rank_pmb_hits(question.strip(), raw_hits)
                stage(
                    "pmb_filter",
                    {"raw": pmb_raw, "after_html_filter": len(ranked)},
                )
                if not ranked:
                    stage("pmb_enrich")
                    ranked = enrich_pmb_hits(question.strip(), raw_hits)
                    # Segunda passagem: buscar só pelo sobrenome/âncora no portal
                    # (HTML da frase completa muitas vezes omite o nome no trecho).
                    if not ranked:
                        anchors = distinctive_tokens(question)
                        if anchors:
                            anchor = max(anchors, key=len)
                            if len(anchor) >= 5:
                                stage("pmb_anchor", {"anchor": anchor})
                                alt = search_pmb_portal(anchor)
                                if alt.get("status") == "ok" and alt.get("hits"):
                                    # Só enrich (PDF/JSON) — não reabrir HTML frouxo.
                                    ranked = enrich_pmb_hits(
                                        question.strip(), alt["hits"]
                                    )
                                    pmb_raw = max(pmb_raw, len(alt["hits"]))
                    enriched_count = sum(
                        1 for h in ranked if h.get("enriched")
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
                    evidences = _tag_provenance(
                        pmb_hits_as_evidences(
                            ranked, limit=pmb_cap, municipality=muni
                        ),
                        "pmb",
                    )
                    # preservar document_id/página do enrich
                    for ev, hit in zip(
                        evidences, ranked[: len(evidences)], strict=False
                    ):
                        if hit.get("document_id"):
                            ev["document_id"] = hit["document_id"]
                        if hit.get("page_number") is not None:
                            ev["page_number"] = hit["page_number"]
                        if hit.get("enriched"):
                            ev["enriched"] = True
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
    }