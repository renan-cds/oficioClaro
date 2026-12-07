from backend.retrieval.match_policy import (
    classify_token,
    distinctive_tokens,
    has_legal_context,
    legal_token_in_text,
    score_hit,
    text_matches_policy,
)
from backend.retrieval.query_router import QueryKind, classify


def test_classify_protocol():
    assert classify("37135").kind == QueryKind.PROTOCOL


def test_classify_phrase_name():
    plan = classify("exoneração ana beatriz corpassi")
    assert plan.kind == QueryKind.PHRASE
    assert plan.prefer_pmb


def test_classify_lexical_short():
    assert classify("pregão").kind == QueryKind.LEXICAL


def test_distinctive_drops_exoneracao():
    dist = distinctive_tokens("exoneração ana beatriz corpassi")
    assert "exoneracao" not in dist
    assert "corpassi" in dist


def test_match_rejects_homonym():
    query = "exoneração ana beatriz corpassi"
    assert not text_matches_policy(
        query, "em substituição a Ana Beatriz Frenhe na comissão"
    )
    assert text_matches_policy(
        query, "Exoneração da servidora Ana Beatriz Corpassi a pedido"
    )


def test_match_rejects_ana_inside_adriana():
    query = "exoneração ana beatriz corpassi"
    assert not text_matches_policy(
        query, "ADRIANA HELENA DOS SANTOS RODRIGUES na listagem funcional"
    )
    # âncora sozinha (sobrenome) ainda pode passar no modo estrito
    assert text_matches_policy(
        query, "Exoneração de Ana Beatriz Corpassi a pedido"
    )


def test_score_prefers_full_name():
    q = "renan costa dos santos"
    a = score_hit(q, "Renan's pizza")
    b = score_hit(q, "Nomeação de Renan Costa dos Santos")
    assert b > a


def test_score_prefers_exoneracao_over_name_list():
    q = "exoneração ana beatriz corpassi"
    listing = (
        "ANA ANGELICA LOPES BOTELHO 0053300638 ANA BEATRIZ CORPASSI "
        "0053300692 ANA C M OLIVEIRA"
    )
    act = (
        "figura a servidora Ana Beatriz Corpassi, matrícula 37015, "
        "em estágio probatório: deixo de exonerar de ofício."
    )
    far_act = (
        "figura a servidora Ana Beatriz Corpassi, matrícula 37015, "
        "nego-lhe provimento. "
        + ("outros atos. " * 80)
        + "exoneracoes: a partir 28/07/2026, portaria exonera Rafael."
    )
    assert score_hit(q, act) > score_hit(q, listing)
    assert score_hit(q, act) > score_hit(q, far_act)
    assert has_legal_context(q, act)
    assert not has_legal_context(q, listing)
    assert not has_legal_context(q, far_act)
    assert legal_token_in_text("exoneracao", "deixo de exonerar de oficio")


def test_pick_portal_anchors_prefers_given_name():
    from backend.retrieval.match_policy import pick_portal_anchors

    anchors = pick_portal_anchors("exoneração renan costa dos santos")
    assert anchors
    assert anchors[0] == "renan"
    assert "santos" not in anchors[:1]


def test_rejects_tokens_from_different_people_on_same_page():
    """Renan Eric + da Costa + dos Santos ≠ Renan Costa dos Santos."""
    q = "renan costa dos santos"
    false_list = (
        "Id. 240576 - WANDERSON DOS SANTOS CORREA; "
        "Id. 242632 - VICTOR AILTON DA COSTA; "
        "Id. 240600 - RENAN ERIC DA SILVA; "
        "Id. 240659 - CELIA MARIA DA SILVA PINHEIRO"
    )
    real = "Nomeação de Renan Costa dos Santos para o cargo em comissão."
    assert text_matches_policy(q, real, strict=True)
    assert not text_matches_policy(q, false_list, strict=True)


def test_token_classes():
    assert classify_token("exoneração") == "GENERIC_LEGAL"
    assert classify_token("corpassi") == "DISTINCTIVE"
    assert classify_token("de") == "STOP"