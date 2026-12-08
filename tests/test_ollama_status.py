"""Ollama: modo off na Fly; URL configurável."""

from __future__ import annotations

from backend.generation.llm import llm_mode, ollama_base_url, ollama_status
from backend.retrieval.lexical_search import _fts_query


def test_llm_mode_off_by_default(monkeypatch):
    monkeypatch.delenv("OFICIO_CLARO_LLM_MODE", raising=False)
    monkeypatch.setenv("OFICIO_CLARO_AUTO_LLM", "0")
    assert llm_mode() == "off"
    st = ollama_status()
    assert st["available"] is False
    assert "2GB" in (st["reason"] or "") or "off" in (st["reason"] or "").lower()


def test_llm_mode_polish_when_auto(monkeypatch):
    monkeypatch.delenv("OFICIO_CLARO_LLM_MODE", raising=False)
    monkeypatch.setenv("OFICIO_CLARO_AUTO_LLM", "1")
    assert llm_mode() == "polish"


def test_ollama_url_env(monkeypatch):
    monkeypatch.setenv("OFICIO_CLARO_OLLAMA_URL", "http://10.0.0.5:11434")
    assert ollama_base_url().endswith("/api/chat")
    assert "10.0.0.5" in ollama_base_url()


def test_fts_query_uses_near_for_names():
    q = _fts_query("renan costa dos santos")
    # FTS5: NEAR(token token …, N) — não NEAR/N (isso quebra o MATCH).
    assert "NEAR(" in q
    assert ", 20)" in q
    assert "OR" in q
