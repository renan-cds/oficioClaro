"""Allowlist de hosts para downloads (anti-SSRF)."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

# Portal oficial do Diário de Bauru (+ CDN eventual do mesmo domínio).
ALLOWED_PDF_HOSTS = frozenset(
    {
        "www2.bauru.sp.gov.br",
        "bauru.sp.gov.br",
        "www.bauru.sp.gov.br",
    }
)


def _is_public_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def is_allowed_pdf_url(url: str, *, resolve_dns: bool = True) -> bool:
    """True se o URL for https no host allowlist e o DNS não apontar para IP privado."""
    raw = (url or "").strip().split("#")[0].split("?")[0]
    if not raw:
        return False
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host not in ALLOWED_PDF_HOSTS:
        return False
    if parsed.username or parsed.password:
        return False
    if not resolve_dns:
        return True
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False
    for info in infos:
        ip = info[4][0]
        if not _is_public_ip(ip):
            return False
    return True
