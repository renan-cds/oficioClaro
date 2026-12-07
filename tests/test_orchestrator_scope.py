"""Recusas semânticas não podem ser apagadas pelo pós-processamento PMB."""

from __future__ import annotations

from backend.generation import ai_orchestrator as ao


def test_pmb_empty_preserves_out_of_scope_internal(monkeypatch):
    monkeypatch.setenv("OFICIO_CLARO_AUTO_LLM", "0")
    monkeypatch.setattr(
        ao,
        "retrieve",
        lambda *a, **k: {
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
    monkeypatch.setattr(
        "backend.generation.deterministic.build_scope_note",
        lambda: "escopo teste",
    )

    response = ao.generate_search_response(
        "Encontre o ofício interno enviado por um servidor da unidade pelo WhatsApp.",
        fast_search=True,
    )
    assert response["status"] == "not_found"
    assert response["refusal_reason"] == "out_of_scope_internal"
    assert "internos" in (response.get("answer") or "").lower()
