from pathlib import Path

from backend.ingestion.pmb_search import parse_pmb_result_html
from backend.retrieval.pmb_augment import rank_pmb_hits

FIXTURES = Path(__file__).parent / "fixtures" / "pmb"


def test_protocol_fixture_count():
    html = (FIXTURES / "protocol_37135.html").read_text(encoding="utf-8")
    hits = parse_pmb_result_html(html, term="37135")
    assert len(hits) == 2
    assert hits[0].get("portal_expected_count") == 2
    assert "37135" in hits[0]["excerpt"]


def test_corpassi_fixture_filters_homonym():
    html = (FIXTURES / "exoneracao_corpassi.html").read_text(encoding="utf-8")
    hits = parse_pmb_result_html(html, term="exoneração ana beatriz corpassi")
    assert len(hits) == 3
    ranked = rank_pmb_hits("exoneração ana beatriz corpassi", hits)
    assert len(ranked) == 1
    assert "corpassi" in ranked[0]["excerpt"].lower()
    assert "frenhe" not in ranked[0]["excerpt"].lower()


def test_nome_renan_fixture_page():
    html = (FIXTURES / "nome_renan.html").read_text(encoding="utf-8")
    hits = parse_pmb_result_html(html, term="renan costa dos santos")
    assert len(hits) == 1
    assert hits[0]["page_number"] == 12
    assert "#page=12" in hits[0]["source_url"]