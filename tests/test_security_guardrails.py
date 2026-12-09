"""Guardrails: path traversal, SSRF allowlist, rate limit, document_id."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.safe_paths import safe_data_file, sanitize_document_id
from backend.api.url_allowlist import is_allowed_pdf_url
from backend.paths import EXTRACTED_DIR


def test_sanitize_document_id_rejects_traversal() -> None:
    assert sanitize_document_id("dom_20251002_4042") == "dom_20251002_4042"
    assert sanitize_document_id("../catalog/usage_events") is None
    assert sanitize_document_id("/etc/passwd") is None
    assert sanitize_document_id("dom_2025/../x") is None
    assert sanitize_document_id("a" * 100) is None


def test_safe_data_file_stays_under_base(tmp_path: Path) -> None:
    base = tmp_path / "extracted"
    base.mkdir()
    ok = safe_data_file(base, "dom_20251002_4042", ".json")
    assert ok is not None
    assert ok.parent == base.resolve()
    assert safe_data_file(base, "../secret", ".json") is None


def test_summary_rejects_traversal_document_id() -> None:
    client = TestClient(app)
    res = client.get(
        "/api/summary",
        params={
            "document_id": "../catalog/usage_events",
            "page": 1,
            "query": "renan",
        },
    )
    assert res.status_code == 400


def test_pdf_rejects_traversal_document_id() -> None:
    client = TestClient(app)
    res = client.get("/api/pdf/../catalog/secret")
    # Starlette pode 404 no path; se chegar à rota, 400.
    assert res.status_code in {400, 404}


def test_url_allowlist_blocks_private_and_foreign() -> None:
    assert is_allowed_pdf_url(
        "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/x.pdf",
        resolve_dns=False,
    )
    assert not is_allowed_pdf_url("https://evil.example/x.pdf", resolve_dns=False)
    assert not is_allowed_pdf_url("http://www2.bauru.sp.gov.br/x.pdf", resolve_dns=False)
    assert not is_allowed_pdf_url("https://127.0.0.1/x.pdf", resolve_dns=False)


def test_rate_limit_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.api.rate_limit as rl

    monkeypatch.setenv("OFICIO_RATE_LIMIT", "1")
    monkeypatch.setenv("OFICIO_RL_SUMMARY_MAX", "3")
    monkeypatch.setenv("OFICIO_RL_SUMMARY_WINDOW", "60")
    with rl._LOCK:
        rl._HITS.clear()

    client = TestClient(app)
    params = {
        "document_id": "dom_20230914_3745",
        "page": 2,
        "query": "conselho",
    }
    codes = [
        client.get("/api/summary", params=params).status_code for _ in range(5)
    ]
    assert 429 in codes
    assert codes.count(429) >= 1


@pytest.mark.skipif(
    not any(EXTRACTED_DIR.glob("dom_*.json")),
    reason="sem JSON extraído local",
)
def test_load_adjacent_ignores_bad_id() -> None:
    from backend.retrieval.page_context import load_adjacent_pages

    packed = load_adjacent_pages("../catalog/usage_events", 1, radius=0)
    assert packed["source"] == "none"
    assert packed["pages"] == {}
