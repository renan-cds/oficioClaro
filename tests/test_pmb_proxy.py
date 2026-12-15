"""Testes do transporte de proxy BR (Vercel gru1) para o portal PMB."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import httpx

from backend.ingestion.pmb_proxy import PMBProxyTransport, normalize_proxy_url


def test_normalize_proxy_url_appends_default_path():
    assert (
        normalize_proxy_url("https://meu-proxy.vercel.app")
        == "https://meu-proxy.vercel.app/api/pmb-proxy"
    )
    assert (
        normalize_proxy_url("https://meu-proxy.vercel.app/")
        == "https://meu-proxy.vercel.app/api/pmb-proxy"
    )
    assert (
        normalize_proxy_url("https://meu-proxy.vercel.app/api/pmb-proxy")
        == "https://meu-proxy.vercel.app/api/pmb-proxy"
    )
    assert normalize_proxy_url("") == ""


def test_pmb_proxy_transport_rewrites_only_pmb_hosts():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text="ok")

    transport = PMBProxyTransport(
        "https://proxy.vercel.app",
        "segredo-123",
        inner=httpx.MockTransport(handler),
    )

    with httpx.Client(transport=transport) as client:
        r1 = client.get(
            "https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx?a=2026&m=12"
        )
        assert r1.status_code == 200

        r2 = client.get("https://example.com/hello")
        assert r2.status_code == 200

    assert len(seen) == 2

    # 1ª chamada (PMB) redirecionada ao proxy com token e URL original na query
    proxied = seen[0]
    assert str(proxied.url).startswith("https://proxy.vercel.app/api/pmb-proxy?")
    qs = parse_qs(urlparse(str(proxied.url)).query)
    assert qs["url"] == [
        "https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx?a=2026&m=12"
    ]
    assert proxied.headers.get("x-proxy-token") == "segredo-123"

    # 2ª chamada (externa) passa direto sem token
    direct = seen[1]
    assert str(direct.url) == "https://example.com/hello"
    assert "x-proxy-token" not in direct.headers
