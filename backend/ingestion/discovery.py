"""Esboço de descoberta da próxima edição DO (um GET, sem baixar)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from backend.paths import ROOT

PORTAL = "https://www2.bauru.sp.gov.br/"
DO_LINK_RE = re.compile(
    r"do_(?P<date>\d{8})_(?P<rest>[^\"'\s>]+\.pdf)",
    re.IGNORECASE,
)
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
DISCOVERY_PATH = ROOT / "docs" / "discovery.md"


def probe_listing(listing_url: str | None = None) -> dict[str, Any]:
    """Consulta uma única URL pública do portal e anota links DO observados."""
    url = listing_url or PORTAL
    result: dict[str, Any] = {
        "listing_url": url,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "status_code": None,
        "mechanism": "não verificado",
        "observed_do_links": [],
        "error": None,
    }
    try:
        response = httpx.get(url, timeout=TIMEOUT, follow_redirects=True)
        result["status_code"] = response.status_code
        if response.status_code != 200:
            result["error"] = f"HTTP {response.status_code}"
            return result
        html = response.text
        links = sorted(set(DO_LINK_RE.findall(html)))
        pdf_links = [f"do_{date}_{rest}" for date, rest in links]
        result["observed_do_links"] = pdf_links[:50]
        if pdf_links:
            result["mechanism"] = "links_do_em_html"
        else:
            result["mechanism"] = "nenhum_link_do_detectado_no_html"
        return result
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
        return result


def write_discovery_report(payload: dict[str, Any] | None = None) -> Path:
    data = payload or probe_listing()
    lines = [
        "# Descoberta da próxima edição DO",
        "",
        "Este arquivo é gerado por `backend/ingestion/discovery.py`.",
        "Nenhum PDF listado aqui é baixado automaticamente.",
        "",
        f"- URL consultada: `{data.get('listing_url')}`",
        f"- Status HTTP: `{data.get('status_code')}`",
        f"- Mecanismo observado: **{data.get('mechanism')}**",
        f"- Verificado em: {data.get('checked_at')}",
    ]
    if data.get("error"):
        lines.append(f"- Erro: `{data['error']}`")
    lines.extend(["", "## Links DO observados (amostra)", ""])
    observed = data.get("observed_do_links") or []
    if observed:
        for link in observed:
            lines.append(f"- `{link}`")
    else:
        lines.append("- nenhum")
    DISCOVERY_PATH.parent.mkdir(parents=True, exist_ok=True)
    DISCOVERY_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return DISCOVERY_PATH