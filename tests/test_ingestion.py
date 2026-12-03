"""Testes de ingestão e metadados (sem rede quando os dados já existem)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.ingestion.downloader import is_pdf, sha256_bytes
from backend.ingestion.metadata import document_id_from_url, load_sources
from backend.paths import ROOT, SOURCES_PATH


def test_sources_list_has_six_do_pdfs() -> None:
    sources = load_sources()
    assert len(sources) == 6
    golden = [s for s in sources if s.is_golden]
    assert len(golden) == 3
    assert {s.golden_case for s in golden} == {"A", "B", "C"}
    assert all(s.publication_type == "DO" for s in sources)
    assert all(s.source_url.startswith("https://www2.bauru.sp.gov.br/") for s in sources)
    assert sources[0].is_golden


def test_document_id_from_url() -> None:
    url = "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2023/09/do_20230914_3745.pdf"
    assert document_id_from_url(url) == "dom_20230914_3745"


def test_document_id_especial_from_url() -> None:
    url = "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2026/11/do_20261113_especial_33.pdf"
    assert document_id_from_url(url) == "dom_20261113_especial_33"


def test_pdf_magic_validation() -> None:
    assert is_pdf(b"%PDF-1.7....")
    assert not is_pdf(b"<html>not pdf</html>")


def test_sha256_stable() -> None:
    assert sha256_bytes(b"abc") == sha256_bytes(b"abc")
    assert sha256_bytes(b"abc") != sha256_bytes(b"abcd")


def test_sources_json_exists() -> None:
    assert SOURCES_PATH.exists()
    payload = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    assert payload["municipality"] == "Bauru"
    assert len(payload["documents"]) == 6


def test_schemas_exist() -> None:
    schemas = ROOT / "schemas"
    for name in ("document.schema.json", "page.schema.json", "chunk.schema.json", "response.schema.json"):
        assert (schemas / name).exists()
