"""Testes v2: busca direta no site da PMB, proxy, enrich em memória e download same-origin."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.pdf_urls import download_url, official_source_url, viewer_url
from backend.indexing.database import connect, init_schema, upsert_document
from backend.ingestion.pmb_proxy import PMBProxyTransport, build_pmb_client
from backend.ingestion.pmb_search import (
    MODE_EXACT,
    MODE_WORD,
    extract_pdf_url_metadata,
    parse_pmb_result_html,
    pmb_hits_as_evidences,
    search_pmb_multi,
)
from backend.ingestion.pmb_site_search import (
    clear_site_search_cache,
    search_pmb_site,
    select_relevant_sections,
)
from backend.retrieval import pmb_enrich


def test_extract_pdf_url_metadata_ordinary_and_special() -> None:
    meta_ord = extract_pdf_url_metadata(
        "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2021/11/do_20211109_3476.pdf#page=4",
        label="DO 3.476 - 09/11/2021",
    )
    assert meta_ord["document_id"] == "dom_20211109_3476"
    assert meta_ord["publication_date"] == "2021-11-09"
    assert meta_ord["edition"] == 3476
    assert meta_ord["edition_label"] is None

    meta_esp = extract_pdf_url_metadata(
        "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2026/11/do_20261113_especial_33.pdf",
        label="DO Especial 33 - 13/11/2026",
    )
    assert meta_esp["document_id"] == "dom_20261113_especial_33"
    assert meta_esp["publication_date"] == "2026-11-13"
    assert meta_esp["edition"] is None
    assert meta_esp["edition_label"] == "especial_33"


def test_parse_pmb_result_html_and_evidences_include_dates() -> None:
    html = """
    <span id="resultSummary">Retornados 1 Resultados</span>
    <b>1.) <a href='/arquivos/sist_diariooficial/2022/04/do_20220415_3520.pdf'>DO 3.520 - 15/04/2022</a></b>
    <br />Página 5 — Termo de posse de Maria da Silva.
    """
    hits = parse_pmb_result_html(html, term="Maria da Silva")
    assert len(hits) == 1
    assert hits[0]["document_id"] == "dom_20220415_3520"
    assert hits[0]["publication_date"] == "2022-04-15"
    assert hits[0]["edition"] == 3520
    assert hits[0]["edition_label"] is None

    ev = pmb_hits_as_evidences(hits)
    assert ev[0]["publication_date"] == "2022-04-15"
    assert ev[0]["document_id"] == "dom_20220415_3520"
    assert ev[0]["edition"] == 3520


def test_search_pmb_multi_runs_word_and_exact_and_dedupes() -> None:
    seen_posts: list[dict[str, str]] = []
    form_html = """
    <input id="__VIEWSTATE" value="vs1" />
    <input id="__VIEWSTATEGENERATOR" value="vsg1" />
    <input id="__EVENTVALIDATION" value="ev1" />
    <input type="radio" name="ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$grpPesquisaTipo" value="rbPesquisaPalavra" />
    <input type="radio" name="ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$grpPesquisaTipo" value="rbPesquisaFrase" />
    """
    res_word = """
    <b>1.) <a href='/arquivos/sist_diariooficial/2021/03/do_20210310_3380.pdf'>DO 3.380 - 10/03/2021</a></b>
    <br />Edital de concurso ACS Santa Edwirges.
    """
    res_exact = """
    <b>1.) <a href='/arquivos/sist_diariooficial/2021/03/do_20210310_3380.pdf'>DO 3.380 - 10/03/2021</a></b>
    <br />Edital de concurso público ACS Santa Edwirges com lista completa de aprovados na unidade.
    <br><br>
    <b>2.) <a href='/arquivos/sist_diariooficial/2022/04/do_20220415_3520.pdf'>DO 3.520 - 15/04/2022</a></b>
    <br />Página 2 — Posse de agente comunitário Santa Edwirges.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, text=form_html)
        body = request.read().decode("utf-8")
        qs = {k: v[0] for k, v in parse_qs(body).items()}
        seen_posts.append(qs)
        mode = qs.get("ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$grpPesquisaTipo")
        if mode == MODE_EXACT:
            return httpx.Response(200, text=res_exact)
        return httpx.Response(200, text=res_word)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        out = search_pmb_multi(
            ["Santa Edwirges"],
            modes=(MODE_WORD, MODE_EXACT),
            client=client,
        )

    assert out["status"] == "ok"
    assert len(seen_posts) == 2
    assert {
        p["ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$grpPesquisaTipo"]
        for p in seen_posts
    } == {MODE_WORD, MODE_EXACT}
    assert out["hit_count"] == 2
    # Dedupe preserva o excerpt mais completo
    assert "lista completa" in out["hits"][0]["excerpt"]
    assert len(out["hits"][0]["matched_queries"]) == 2


def test_pmb_site_search_dom_plus_sections_and_ttl_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_site_search_cache()
    monkeypatch.setenv("OFICIO_PMB_SITE_CACHE_TTL_S", "300")

    sections = select_relevant_sections("concurso ACS Santa Edwirges", intent="temporal_roster")
    sec_ids = {s["id"] for s in sections}
    assert "administracao_concursos" in sec_ids
    assert "saude_portal" in sec_ids

    leg_sections = select_relevant_sections("decreto iptu seplan", intent="normative_lookup")
    assert any(s["id"] == "seplan_legislacoes" for s in leg_sections)

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(f"{request.method} {url}")
        if "diariooficial.aspx" in url and request.method == "GET":
            return httpx.Response(
                200,
                text='<input id="__VIEWSTATE" value="vs" /><input type="radio" name="grpPesquisaTipo" value="rbPesquisaPalavra" />',
            )
        if "diariooficial.aspx" in url and request.method == "POST":
            return httpx.Response(
                200,
                text="<b>1.) <a href='/arquivos/sist_diariooficial/2024/01/do_20240110_3800.pdf'>DO 3.800 - 10/01/2024</a></b><br />Santa Edwirges ACS.",
            )
        if "concursos.aspx" in url:
            return httpx.Response(
                200,
                text='<a href="/arquivos/concursos/edital_acs_2021.pdf">Edital ACS Santa Edwirges 10/03/2021</a>',
            )
        if "/saude/" in url:
            return httpx.Response(
                200,
                text='<a href="/arquivos/saude/escala_ubs.pdf">Escala UBS Santa Edwirges</a>',
            )
        return httpx.Response(404, text="not found")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res1 = search_pmb_site(
        ["Santa Edwirges"],
        intent="temporal_roster",
        client=client,
    )
    assert res1["status"] == "ok"
    assert res1["cached"] is False
    assert len(res1["dom_hits"]) == 1
    assert len(res1["section_hits"]) >= 1
    urls = [h["source_url"] for h in res1["hits"]]
    assert any("edital_acs_2021.pdf" in u for u in urls)

    calls_after_first = len(calls)
    res2 = search_pmb_site(
        ["Santa Edwirges"],
        intent="temporal_roster",
        client=client,
    )
    assert res2["status"] == "ok"
    assert res2["cached"] is True
    assert len(calls) == calls_after_first
    client.close()


def test_pmb_enrich_uses_proxy_and_reads_pdf_in_memory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "PORTARIA: Exonera a servidora ANA BEATRIZ CORPASSI, matricula 37015.",
    )
    pdf_bytes = doc.tobytes()
    doc.close()

    seen_proxy_reqs: list[httpx.Request] = []

    def proxy_handler(request: httpx.Request) -> httpx.Response:
        seen_proxy_reqs.append(request)
        return httpx.Response(
            200,
            content=pdf_bytes,
            headers={"content-type": "application/pdf"},
        )

    monkeypatch.setenv("OFICIO_PMB_PROXY_URL", "https://proxy.vercel.app")
    monkeypatch.setenv("OFICIO_PMB_PROXY_TOKEN", "tok-secret")
    monkeypatch.setenv("OFICIO_PMB_ENRICH", "1")
    monkeypatch.setenv("OFICIO_PMB_ENRICH_DOWNLOAD", "1")
    monkeypatch.setenv("OFICIO_PMB_ENRICH_CACHE_DISK", "0")
    monkeypatch.setattr(pmb_enrich, "EXTRACTED_DIR", tmp_path / "extracted")
    monkeypatch.setattr(pmb_enrich, "RAW_DIR", tmp_path / "raw")

    def fake_build_client(**kwargs):
        transport = PMBProxyTransport(
            "https://proxy.vercel.app",
            "tok-secret",
            inner=httpx.MockTransport(proxy_handler),
        )
        return httpx.Client(transport=transport, follow_redirects=False)

    monkeypatch.setattr(pmb_enrich, "build_pmb_client", fake_build_client)

    hit = {
        "rank": 1,
        "title": "DO 4.151 - 09/07/2026",
        "excerpt": "sumario",
        "source_url": "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2026/07/do_20260709_4151.pdf",
    }
    enriched = pmb_enrich.enrich_hit_from_local("exoneração ana beatriz corpassi", hit)
    assert enriched is not None
    assert enriched["page_number"] == 1
    assert enriched["publication_date"] == "2026-07-09"
    assert enriched["edition"] == 4151
    assert len(seen_proxy_reqs) == 1
    assert seen_proxy_reqs[0].headers.get("x-proxy-token") == "tok-secret"
    # Leitura em memória: não gravou arquivo em RAW_DIR
    assert not (tmp_path / "raw" / "dom_20260709_4151.pdf").exists()


def test_pdf_urls_sqlite_fallback_and_same_origin_download(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import backend.api.pdf_urls as pdf_urls_mod
    import backend.api.routes.documents as docs_mod
    import backend.api.rate_limit as rl

    # Sem manifest.json e sem arquivo local em RAW_DIR
    empty_raw = tmp_path / "raw"
    empty_raw.mkdir()
    db_file = tmp_path / "oficio_claro.db"
    conn = connect(db_file)
    init_schema(conn)
    upsert_document(
        conn,
        {
            "document_id": "dom_20240820_3870",
            "municipality": "Bauru",
            "publication_date": "2024-08-20",
            "publication_type": "DO",
            "edition": 3870,
            "edition_label": None,
            "source_url": "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2024/08/do_20240820_3870.pdf",
            "sha256": "abc",
            "page_count": 12,
        },
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(pdf_urls_mod, "RAW_DIR", empty_raw)
    monkeypatch.setattr(pdf_urls_mod, "load_manifest", lambda: {"documents": {}})
    monkeypatch.setattr(pdf_urls_mod, "db_path", lambda: db_file)

    official = official_source_url("dom_20240820_3870")
    assert official == "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2024/08/do_20240820_3870.pdf"
    assert download_url(document_id="dom_20240820_3870", source_url=official) == "/api/pdf/dom_20240820_3870?download=1"
    assert viewer_url(document_id="dom_20240820_3870", source_url=official, page_number=3) == "/api/pdf/dom_20240820_3870#page=3"

    # Link sem document_id mas de host oficial usa /api/pdf/download
    dl_external = download_url(
        document_id=None,
        source_url="https://www2.bauru.sp.gov.br/arquivos/concursos/edital.pdf",
    )
    assert dl_external is not None and dl_external.startswith("/api/pdf/download?url=")

    # Testa streaming same-origin via TestClient
    monkeypatch.setenv("OFICIO_ALLOWLIST_SKIP_DNS", "1")
    monkeypatch.setenv("OFICIO_RATE_LIMIT", "1")
    monkeypatch.setenv("OFICIO_RL_PDF_DOWNLOAD_MAX", "5")
    with rl._LOCK:
        rl._HITS.clear()

    pdf_payload = b"%PDF-1.4\n%fake-pdf-content\n%%EOF"
    monkeypatch.setattr(
        docs_mod,
        "build_pmb_client",
        lambda **kwargs: httpx.Client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, content=pdf_payload)
            )
        ),
    )

    client = TestClient(app)

    # 1) /api/pdf/{document_id}?download=1 faz streaming same-origin (sem 302)
    res_doc = client.get("/api/pdf/dom_20240820_3870?download=1", follow_redirects=False)
    assert res_doc.status_code == 200
    assert res_doc.headers["content-type"] == "application/pdf"
    assert "attachment" in res_doc.headers["content-disposition"]
    assert res_doc.content == pdf_payload

    # 2) /api/pdf/download?url=... valida allowlist e faz streaming
    res_dl = client.get(
        "/api/pdf/download",
        params={"url": "https://www2.bauru.sp.gov.br/arquivos/concursos/edital.pdf"},
    )
    assert res_dl.status_code == 200
    assert "attachment" in res_dl.headers["content-disposition"]
    assert res_dl.content == pdf_payload

    # 3) Anti-SSRF rejeita hosts não permitidos / http / IP privado
    for bad in (
        "https://evil.example/payload.pdf",
        "http://www2.bauru.sp.gov.br/arquivos/x.pdf",
        "https://127.0.0.1/secret.pdf",
    ):
        res_bad = client.get("/api/pdf/download", params={"url": bad})
        assert res_bad.status_code == 403, bad

    # 4) Rate limit protege /api/pdf/download
    codes = [
        client.get(
            "/api/pdf/download",
            params={"url": "https://www2.bauru.sp.gov.br/arquivos/concursos/edital.pdf"},
        ).status_code
        for _ in range(6)
    ]
    assert 429 in codes


def test_render_yaml_enables_pmb_search_and_proxy_vars() -> None:
    content = Path(__file__).resolve().parents[1].joinpath("render.yaml").read_text(encoding="utf-8")
    assert "OFICIO_PMB_SEARCH" in content
    assert 'value: "1"' in content
    assert "OFICIO_PMB_PROXY_URL" in content
    assert "OFICIO_PMB_PROXY_TOKEN" in content
