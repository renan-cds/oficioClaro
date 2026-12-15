"""Reescrita de perguntas em tom de chat."""

from __future__ import annotations

from backend.retrieval.match_policy import distinctive_tokens
from backend.retrieval.query_rewrite import (
    is_single_word_query,
    looks_chatty,
    rewrite_deterministic,
    rewrite_query,
    validate_groq_query,
)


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


def test_single_word_skips_rewrite():
    assert is_single_word_query("corpassi")
    r = rewrite_query("corpassi")
    assert r.method == "identity"
    assert r.query == "corpassi"
    assert not looks_chatty("corpassi")


def test_clean_name_not_chatty():
    assert not looks_chatty("Higino Diego")
    assert not looks_chatty("ana beatriz corpassi")


def test_chat_phrase_is_chatty():
    assert looks_chatty("diga mais publico Higino Diego")
    assert looks_chatty("me fala sobre renan costa dos santos")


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


def test_validate_groq_rejects_invented_name():
    assert (
        validate_groq_query(
            "diga mais publico Higino Diego",
            "Maria da Silva inventada",
        )
        is None
    )


def test_validate_groq_accepts_grounded_name():
    out = validate_groq_query(
        "diga mais publico Higino Diego",
        "Higino Diego",
    )
    assert out is not None
    assert "higino" in out.lower()
    assert "diego" in out.lower()


def test_rewrite_query_uses_groq_when_chatty(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("OFICIO_GROQ_REWRITE", "1")

    def fake_groq(question: str) -> str | None:
        assert "Higino" in question
        return "Higino Diego"

    monkeypatch.setattr(
        "backend.retrieval.query_rewrite._groq_rewrite", fake_groq
    )
    r = rewrite_query("diga mais publico Higino Diego")
    assert r.method == "groq"
    assert "higino" in r.query.lower()
    assert "diga" not in r.query.lower().split()


def test_rewrite_strips_prefeitura_bauru_boilerplate_and_fixes_aposentaria():
    q = "regras para aposentaria de servidor prefeitura municipal de bauru"
    r = rewrite_deterministic(q)
    assert r.query.lower() == "regras aposentadoria"

    # Pós-Groq também limpa boilerplate caso o modelo devolva "prefeitura municipal bauru"
    v = validate_groq_query(q, "regras aposentadoria prefeitura municipal bauru")
    assert v is not None
    assert v.lower() == "regras aposentadoria"

    # Preserva Conselho Municipal de Saúde intacto
    cms = rewrite_deterministic("Conselho Municipal de Saúde")
    assert "conselho" in cms.query.lower()
    assert "municipal" in cms.query.lower()
    assert "saúde" in cms.query.lower() or "saude" in cms.query.lower()

