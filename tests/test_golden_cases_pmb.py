import json
from pathlib import Path

from backend.ingestion.pmb_search import parse_pmb_result_html
from backend.retrieval.pmb_augment import rank_pmb_hits
from backend.retrieval.query_router import QueryKind, classify

ROOT = Path(__file__).parent
CASES = json.loads((ROOT / "golden_cases_pmb.json").read_text(encoding="utf-8"))


def test_golden_cases_pmb_fixtures():
    for case in CASES:
        html = (ROOT / case["fixture"]).read_text(encoding="utf-8")
        hits = parse_pmb_result_html(html, term=case["query"])
        plan = classify(case["query"])
        if case["kind"] == "protocol":
            assert plan.kind == QueryKind.PROTOCOL
            assert len(hits) >= case["min_hits"]
            blob = " ".join(h.get("excerpt") or "" for h in hits).lower()
            for term in case["must_match_terms"]:
                assert term.lower() in blob
            continue

        assert plan.kind in {QueryKind.PHRASE, QueryKind.ACT_NUMBER, QueryKind.LEXICAL}
        ranked = rank_pmb_hits(case["query"], hits)
        if "after_filter_min" in case:
            assert len(ranked) >= case["after_filter_min"]
        if "min_hits" in case:
            assert len(hits) >= case["min_hits"]
        blob = " ".join(h.get("excerpt") or "" for h in ranked or hits).lower()
        for term in case.get("must_match_terms") or []:
            assert term.lower() in blob
        for term in case.get("must_not_match_terms") or []:
            assert term.lower() not in blob
        if case.get("expect_page") is not None:
            assert hits[0].get("page_number") == case["expect_page"]
