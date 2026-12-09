"""Reescrita de perguntas em tom de chat."""

from __future__ import annotations

from backend.retrieval.match_policy import distinctive_tokens
from backend.retrieval.query_rewrite import rewrite_deterministic, rewrite_query


def test_rewrite_me_fala_corpassi():
    r = rewrite_deterministic(
        "Me fala de exoneração da servidora Ana Beatriz Corpassi."
    )
    assert r.changed
    q = r.query.lower()
    assert "corpassi" in q
    assert "ana" in q
    assert "fala" not in q.split()
    assert "servidora" not in q


def test_rewrite_quero_arquivos_relacionados():
    r = rewrite_deterministic(
        "quero arquivos relacionados à ana beatriz corpassi"
    )
    assert r.changed
    q = r.query.lower()
    assert "corpassi" in q
    assert "quero" not in q
    assert "arquivos" not in q
    assert "relacionados" not in q


def test_rewrite_identity_for_clean_name():
    r = rewrite_deterministic("ana beatriz corpassi")
    assert "corpassi" in r.query.lower()
    # Sem conversa — pode ser identity ou limpeza mínima
    assert "ana" in r.query.lower()


def test_punctuation_not_in_distinctive():
    dist = distinctive_tokens("Ana Beatriz Corpassi.")
    assert "corpassi" in dist
    assert "corpassi." not in dist


def test_rewrite_query_without_groq_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = rewrite_query("me fala sobre renan costa dos santos")
    assert r.method in {"deterministic", "identity"}
    assert "renan" in r.query.lower()
    assert "fala" not in r.query.lower().split()


def test_rewrite_diga_mais_publico_name():
    r = rewrite_deterministic("diga mais publico Higino Diego")
    assert r.changed
    q = r.query.lower()
    assert "higino" in q
    assert "diego" in q
    assert "diga" not in q.split()
    assert "mais" not in q.split()
    assert "publico" not in q.split()
    dist = distinctive_tokens("diga mais publico Higino Diego")
    assert "higino" in dist and "diego" in dist
    assert "diga" not in dist and "publico" not in dist
