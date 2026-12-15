#!/usr/bin/env python3
"""
Descobre e baixa edições do Diário Oficial a partir das listagens mensais do portal.

Uso típico (na rede que alcança www2.bauru.sp.gov.br):

  python scripts/harvest_dom.py --from-year 2020 --to-year 2026 --discover
  python scripts/harvest_dom.py --download --max 200 --delay 0.4
  python scripts/harvest_dom.py --write-merged-sources
  python scripts/run_pipeline.py --skip-download  # após imports/goldens locais
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.catalog import export_merged_sources, load_inventory, merge_discoveries
from backend.ingestion.dom_listing import listing_url, parse_listing_html
from backend.ingestion.downloader import download_pdf
from backend.ingestion.metadata import SourceDocument
from backend.ingestion.pmb_proxy import build_pmb_client
from backend.paths import RAW_DIR

DEFAULT_TIMEOUT = httpx.Timeout(90.0, connect=45.0)


def _client(http_first: bool) -> httpx.Client:
    return build_pmb_client(timeout=DEFAULT_TIMEOUT, follow_redirects=True, http2=False)


def fetch_listing(
    year: int,
    month: int,
    *,
    http_first: bool = True,
) -> tuple[str | None, str | None]:
    errors: list[str] = []
    pad_options = (True, False) if month < 10 else (True,)
    fallback_html: tuple[str, str] | None = None
    for zero_pad in pad_options:
        for use_https in (not http_first, http_first):
            url = listing_url(year, month, use_https=use_https, zero_pad=zero_pad)
            try:
                with _client(http_first) as client:
                    response = client.get(url)
                    if response.status_code == 200 and len(response.text) > 500:
                        items = parse_listing_html(
                            response.text, listing_year=year, listing_month=month
                        )
                        if items:
                            return response.text, url
                        if fallback_html is None:
                            fallback_html = (response.text, url)
                        break
                    errors.append(f"{url} HTTP {response.status_code}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{url} {exc}")
    if fallback_html is not None:
        return fallback_html
    return None, "; ".join(errors)


def discover_range(
    *,
    from_year: int,
    to_year: int,
    http_first: bool,
) -> dict:
    discovered: list[dict] = []
    failures: list[dict] = []
    for year in range(from_year, to_year + 1):
        for month in range(1, 13):
            html, meta = fetch_listing(year, month, http_first=http_first)
            if html is None:
                failures.append({"year": year, "month": month, "error": meta})
                continue
            items = parse_listing_html(html, listing_year=year, listing_month=month)
            for item in items:
                discovered.append(item.to_catalog_item())
            time.sleep(0.25)
    inventory = merge_discoveries(discovered)
    return {
        "discovered_new": len(discovered),
        "inventory_total": inventory.get("count", 0),
        "listing_failures": failures,
        "sample_ids": [d["document_id"] for d in discovered[:8]],
    }


def download_catalog(
    *,
    max_items: int,
    delay: float,
    only_missing: bool,
) -> dict:
    inventory = load_inventory()
    docs = inventory.get("documents", [])
    results: list[dict] = []
    count = 0
    with build_pmb_client(timeout=DEFAULT_TIMEOUT, follow_redirects=True) as client:
        for item in docs:
            if count >= max_items:
                break
            source = SourceDocument(
                document_id=item["document_id"],
                publication_date=item["publication_date"],
                source_url=item["source_url"],
                edition=item.get("edition"),
                edition_label=item.get("edition_label"),
                role="catalog",
            )
            path = RAW_DIR / source.filename
            if only_missing and path.exists():
                continue
            try:
                record = download_pdf(source, client=client, raw_dir=RAW_DIR)
                results.append(record)
                count += 1
            except Exception as exc:  # noqa: BLE001
                results.append(
                    {
                        "document_id": source.document_id,
                        "status": "failed",
                        "error": str(exc),
                    }
                )
            time.sleep(delay)
    ok = sum(1 for r in results if r.get("status") in {"downloaded", "skipped", "imported"})
    fail = len(results) - ok
    return {"attempted": len(results), "ok": ok, "failed": fail, "results_tail": results[-5:]}


def main() -> None:
    parser = argparse.ArgumentParser(description="Harvest DOM Bauru — listagens mensais.")
    parser.add_argument(
        "--from-year",
        type=int,
        default=2017,
        help="Escopo mínimo Ofício Claro (cobre caso ouro C e DO digital atual).",
    )
    parser.add_argument("--to-year", type=int, default=datetime.now().year)
    parser.add_argument("--discover", action="store_true", help="Varre listagens mês a mês.")
    parser.add_argument("--download", action="store_true", help="Baixa PDFs do catálogo.")
    parser.add_argument("--max", type=int, default=100, help="Limite de PDFs no download.")
    parser.add_argument("--delay", type=float, default=0.35, help="Pausa entre downloads.")
    parser.add_argument("--https-first", action="store_true", help="Tenta HTTPS antes de HTTP.")
    parser.add_argument("--write-merged-sources", action="store_true")
    parser.add_argument(
        "--scope",
        default="do_diario_oficial",
        help="Escopo em portal_seeds.json (default: do_diario_oficial).",
    )
    args = parser.parse_args()

    report: dict = {"at": datetime.now(timezone.utc).isoformat()}
    if args.discover:
        report["discover"] = discover_range(
            from_year=args.from_year,
            to_year=args.to_year,
            http_first=not args.https_first,
        )
    if args.download:
        report["download"] = download_catalog(
            max_items=args.max,
            delay=args.delay,
            only_missing=True,
        )
    if args.write_merged_sources:
        path = export_merged_sources()
        report["merged_sources"] = str(path)

    if not any([args.discover, args.download, args.write_merged_sources]):
        parser.error("Informe --discover, --download e/ou --write-merged-sources")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()