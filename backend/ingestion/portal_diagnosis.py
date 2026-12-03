"""Diagnóstico de repositórios de arquivo no domínio da PMB."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from backend.paths import DATA_DIR

SEEDS_PATH = DATA_DIR / "catalog" / "portal_seeds.json"
REPORT_JSON = DATA_DIR / "processed" / "portal_diagnosis.json"
REPORT_MD = Path(__file__).resolve().parents[2] / "docs" / "portal_diagnosis.md"

PDF_HREF_RE = re.compile(r"""(?P<href>[^'"\s>]+\.pdf)""", re.IGNORECASE)
ARQUIVOS_RE = re.compile(r"""(?P<path>/arquivos[a-z0-9/_\-]*|arquivos[^'"\s>]*)""", re.IGNORECASE)
SCOPE_KEYWORDS = {
    "do_diario_oficial": ("sist_diariooficial", "diariooficial", "do_20"),
    "juridico_contratos": ("contratos.aspx", "Contrato"),
    "seplan_legislacoes": ("seplan/legislacoes",),
    "financas_legislacoes": ("financas/legislacoes",),
    "sist_juridico_arquivos2": ("sist_juridico", "arquivos2"),
}


def load_seeds() -> dict[str, Any]:
    return json.loads(SEEDS_PATH.read_text(encoding="utf-8"))


def classify_url(url: str) -> list[str]:
    lowered = url.lower()
    matches: list[str] = []
    for scope_id, tokens in SCOPE_KEYWORDS.items():
        if any(token.lower() in lowered for token in tokens):
            matches.append(scope_id)
    return matches or ["unclassified"]


def probe_url(url: str, *, timeout: float = 8.0) -> dict[str, Any]:
    result: dict[str, Any] = {
        "url": url,
        "reachable_direct": False,
        "status_code": None,
        "pdf_links_sample": [],
        "arquivo_paths_sample": [],
        "scopes_detected": [],
        "error": None,
    }
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            response = client.get(url)
            result["status_code"] = response.status_code
            result["reachable_direct"] = response.status_code == 200
            if response.status_code == 200:
                html = response.text
                pdfs = sorted(set(PDF_HREF_RE.findall(html)))[:40]
                paths = sorted(set(ARQUIVOS_RE.findall(html)))[:40]
                result["pdf_links_sample"] = [
                    urljoin(url, href) if not href.startswith("http") else href for href in pdfs
                ]
                result["arquivo_paths_sample"] = paths
                scopes: set[str] = set()
                for link in result["pdf_links_sample"]:
                    scopes.update(classify_url(link))
                scopes.update(classify_url(url))
                result["scopes_detected"] = sorted(scopes)
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
        result["scopes_detected"] = classify_url(url)
    return result


def build_report(*, extra_urls: list[str] | None = None) -> dict[str, Any]:
    seeds = load_seeds()
    urls: list[str] = []
    for scope in seeds.get("scopes", []):
        urls.extend(scope.get("entry_urls") or [])
    if extra_urls:
        urls.extend(extra_urls)
    urls = sorted(set(urls))

    probes = [probe_url(url) for url in urls]
    by_scope: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in seeds["scopes"]}
    for scope in seeds["scopes"]:
        sid = scope["id"]
        by_scope[sid].append(
            {
                "scope": scope,
                "probes": [p for p in probes if sid in p.get("scopes_detected", []) or any(
                    sid == s["id"]
                    for s in seeds["scopes"]
                    if p["url"] in (s.get("entry_urls") or [])
                )],
            }
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hosts": seeds.get("hosts"),
        "probes": probes,
        "scopes": seeds.get("scopes"),
        "delimitation_examples": seeds.get("delimitation_examples"),
        "recommended_scopes_oficio_claro": seeds.get("recommended_scopes_oficio_claro"),
        "notes": (
            "Probes diretas podem falhar na cloud (timeout SSL). "
            "Use WebFetch do agente ou rede local para preencher amostras."
        ),
    }


def write_report(report: dict[str, Any] | None = None) -> tuple[Path, Path]:
    report = report or build_report()
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Diagnóstico — arquivos no portal PMB",
        "",
        f"Gerado em: {report['generated_at']}",
        "",
        "## Escopos delimitáveis",
        "",
        "| ID | Área | Uso Ofício Claro |",
        "| --- | --- | --- |",
    ]
    for scope in report.get("scopes", []):
        lines.append(
            f"| `{scope['id']}` | {scope.get('area', '')} | {scope.get('oficio_claro', '')} |"
        )
    lines.extend(
        [
            "",
            "## Exemplos de delimitação",
            "",
            "```json",
            json.dumps(report.get("delimitation_examples", {}), ensure_ascii=False, indent=2),
            "```",
            "",
            "## Sondagem direta (VM)",
            "",
        ]
    )
    for probe in report.get("probes", []):
        status = probe.get("status_code")
        err = probe.get("error")
        lines.append(f"- `{probe['url']}` — HTTP {status}" + (f" — {err}" if err else ""))
        if probe.get("pdf_links_sample"):
            lines.append(f"  - PDFs: {len(probe['pdf_links_sample'])} amostras")
    lines.append("")
    lines.append("Configuração versionada: `data/catalog/portal_seeds.json`.")
    lines.append("")
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")
    return REPORT_JSON, REPORT_MD