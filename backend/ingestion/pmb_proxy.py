"""Cliente HTTP com suporte opcional a proxy BR (ex.: Vercel gru1) para o portal PMB."""

from __future__ import annotations

import os
from urllib.parse import quote, urlparse

import httpx

PMB_HOSTS = frozenset({"www2.bauru.sp.gov.br", "www.bauru.sp.gov.br"})


def normalize_proxy_url(raw: str | None) -> str:
    value = (raw or "").strip().rstrip("/")
    if not value:
        return ""
    parsed = urlparse(value)
    if parsed.path in ("", "/"):
        return f"{value}/api/pmb-proxy"
    return value


def pmb_proxy_config() -> tuple[str, str]:
    url = normalize_proxy_url(
        os.getenv("OFICIO_PMB_PROXY_URL") or os.getenv("PMB_PROXY_URL")
    )
    token = (
        os.getenv("OFICIO_PMB_PROXY_TOKEN")
        or os.getenv("PMB_PROXY_TOKEN")
        or ""
    ).strip()
    return url, token


class PMBProxyTransport(httpx.BaseTransport):
    """Encaminha requisições a *.bauru.sp.gov.br via proxy autenticado em gru1."""

    def __init__(
        self,
        proxy_url: str,
        proxy_token: str = "",
        *,
        inner: httpx.BaseTransport | None = None,
    ) -> None:
        self.proxy_url = normalize_proxy_url(proxy_url)
        self.proxy_token = proxy_token.strip()
        self._inner = inner or httpx.HTTPTransport(http2=False)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        host = (request.url.host or "").lower()
        if host not in PMB_HOSTS:
            return self._inner.handle_request(request)

        sep = "&" if "?" in self.proxy_url else "?"
        proxied_url = f"{self.proxy_url}{sep}url={quote(str(request.url), safe='')}"

        headers = httpx.Headers(
            [(k, v) for k, v in request.headers.raw if k.lower() != b"host"]
        )
        if self.proxy_token:
            headers["x-proxy-token"] = self.proxy_token

        body = request.read()
        proxied_request = httpx.Request(
            method=request.method,
            url=proxied_url,
            headers=headers,
            content=body if body else None,
            extensions=request.extensions,
        )
        return self._inner.handle_request(proxied_request)

    def close(self) -> None:
        self._inner.close()


def build_pmb_client(
    *,
    timeout: httpx.Timeout | float = 90.0,
    follow_redirects: bool = True,
    http2: bool = False,
) -> httpx.Client:
    """Cria httpx.Client que usa proxy BR automaticamente se OFICIO_PMB_PROXY_URL estiver definido."""
    proxy_url, proxy_token = pmb_proxy_config()
    if proxy_url:
        transport = PMBProxyTransport(
            proxy_url,
            proxy_token,
            inner=httpx.HTTPTransport(http2=http2),
        )
        return httpx.Client(
            timeout=timeout,
            follow_redirects=follow_redirects,
            transport=transport,
        )
    return httpx.Client(
        timeout=timeout,
        follow_redirects=follow_redirects,
        http2=http2,
    )
