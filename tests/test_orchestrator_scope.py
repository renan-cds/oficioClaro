"""Recusas semânticas não podem ser apagadas pelo pós-processamento PMB."""

from __future__ import annotations

from backend.generation import ai_orchestrator as ao


def _run_internal(monkeypatch, bag: dict) -> dict:
    monkeypatch.setenv("OFICIO_CLARO_AUTO_LLM", "0")
    monkeypatch.setattr(ao, "retrieve", lambda *a, **k: bag)
    monkeypatch.setattr(
        "backend.generation.deterministic.build_scope_note",
        lambda: "escopo teste",
    )
    return ao.generate_search_response(
        "Encontre o ofício interno enviado por um servidor da unidade pelo WhatsApp.",
        fast_search=True,
    )


def test_pmb_empty_preserves_out_of_scope_internal(monkeypatch):
    response = _run_internal(
        monkeypatch,
        {
            "evidences": [],
            "sources_used": ["pmb_portal"],
            "match_policy": "distinctive_tokens",
            "kind": "phrase",
            "pmb_raw_count": 4,
            "pmb_after_filter": 0,
            "local_hit_count": 0,
            "duration_ms": 1,
            "stages": [],
            "enriched_count": 0,
            "refusal_reason": None,
        },
    )
    assert response["status"] == "not_found"
    assert response["refusal_reason"] == "out_of_scope_internal"
    assert "internos" in (response.get("answer") or "").lower()


def test_pmb_unavailable_preserves_out_of_scope_internal(monkeypatch):
    """CI: portal inacessível não pode virar pmb_unavailable no F5."""
    response = _run_internal(
        monkeypatch,
        {
            "evidences": [],
            "sources_used": [],
            "match_policy": "distinctive_tokens",
            "kind": "phrase",
            "pmb_raw_count": 0,
            "pmb_after_filter": 0,
            "local_hit_count": 0,
            "duration_ms": 1,
            "stages": [],
            "enriched_count": 0,
            "refusal_reason": "pmb_unavailable",
        },
    )
    assert response["refusal_reason"] == "out_of_scope_internal"
    assert response["status"] == "not_found"


def test_out_of_scope_topic_survives_empty_retrieval(monkeypatch):
    monkeypatch.setenv("OFICIO_CLARO_AUTO_LLM", "0")
    monkeypatch.setattr(
        ao,
        "retrieve",
        lambda *a, **k: {
            "evidences": [],
            "sources_used": [],
            "match_policy": "distinctive_tokens",
            "kind": "guard",
            "pmb_raw_count": 0,
            "pmb_after_filter": 0,
            "local_hit_count": 0,
            "duration_ms": 1,
            "stages": [],
            "enriched_count": 0,
            "refusal_reason": "out_of_scope_topic",
            "query_original": "o que voce sabe de pipoca",
            "query_resolved": "o que voce sabe de pipoca",
            "rewrite_method": "identity",
        },
    )
    monkeypatch.setattr(
        "backend.generation.deterministic.build_scope_note",
        lambda: "escopo teste",
    )
    response = ao.generate_search_response(
        "o que voce sabe de pipoca",
        fast_search=True,
    )
    assert response["refusal_reason"] == "out_of_scope_topic"
    assert response["acts"] == []
    assert "documentos oficiais" in (response.get("answer") or "").lower()
