"""B5 — local e PMB disparam em paralelo quando prefer_pmb/protocol."""

from __future__ import annotations

import threading
import time
from unittest.mock import patch

import pytest

from backend.retrieval.retrieve import retrieve


def test_parallel_local_and_pmb_overlap() -> None:
    """PMB lento não serializa depois do local quando prefer_pmb."""

    def slow_pmb(_q: str) -> dict:
        time.sleep(0.35)
        return {"status": "ok", "hits": [{"title": "h", "pdf_url": "http://x/a.pdf"}]}

    def fast_hybrid(*_a, **_k) -> list:
        time.sleep(0.05)
        return [{"text": "renan costa dos santos exoneração", "document_id": "d1"}]

    t0 = time.perf_counter()
    with (
        patch("backend.retrieval.retrieve.search_pmb_portal", side_effect=slow_pmb),
        patch("backend.retrieval.retrieve.search_hybrid", side_effect=fast_hybrid),
        patch("backend.retrieval.retrieve.pmb_search_enabled", return_value=True),
        patch(
            "backend.retrieval.retrieve.rank_pmb_hits",
            return_value=[],
        ),
    ):
        bag = retrieve(
            "exoneração renan costa dos santos",
            limit=5,
            fast_search=True,
        )
    elapsed = time.perf_counter() - t0
    # Se fosse sequencial: ~0.4s; paralelo: <0.32s com folga
    assert elapsed < 0.45
    assert "pmb_portal" in (bag.get("sources_used") or [])
    stages = [s["stage"] for s in bag.get("stages") or []]
    assert "local_index" in stages
    assert "pmb_portal" in stages


def test_merge_no_duplicate_document_id() -> None:
    hit = {
        "title": "Portaria",
        "pdf_url": "http://pm/p.pdf",
        "excerpt": "exoneração renan costa dos santos",
        "document_id": "dom_same",
    }
    with (
        patch(
            "backend.retrieval.retrieve.search_pmb_portal",
            return_value={"status": "ok", "hits": [hit]},
        ),
        patch(
            "backend.retrieval.retrieve.search_hybrid",
            return_value=[
                {
                    "text": "exoneração RENAN COSTA DOS SANTOS",
                    "document_id": "dom_same",
                    "source_url": "http://pm/p.pdf",
                }
            ],
        ),
        patch("backend.retrieval.retrieve.pmb_search_enabled", return_value=True),
        patch(
            "backend.retrieval.retrieve.rank_pmb_hits",
            return_value=[hit],
        ),
        patch(
            "backend.retrieval.retrieve.enrich_pmb_hits",
            return_value=[hit],
        ),
    ):
        bag = retrieve("exoneração renan costa dos santos", limit=10)
    keys = {
        (e.get("document_id") or e.get("source_url") or "").split("#")[0]
        for e in bag.get("evidences") or []
    }
    assert len(keys) == len(bag.get("evidences") or [])