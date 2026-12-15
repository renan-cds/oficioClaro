#!/usr/bin/env python3
"""
Coleta e indexação incremental 100% na nuvem (GitHub Actions + proxy Vercel gru1).

Fluxo:
1. Abre o SQLite atual (ex.: baixado do GitHub Release `db-latest`).
2. Descobre edições no portal PMB para [from_year..to_year] via OFICIO_PMB_PROXY_URL.
3. Filtra apenas edições que ainda não estão em `documents`.
4. Para cada edição faltante (até --max-docs): baixa PDF, extrai texto, indexa
   incrementalmente (documents, chunks, FTS5, identifiers, name_mentions) e remove
   arquivos temporários para manter o runner leve.
5. Faz checkpoint do WAL e muda para journal_mode=DELETE para gerar um único
   arquivo `oficio_claro.db` autocontido pronto para compactação (.db.gz).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.indexing.database import connect, db_path, init_schema
from backend.indexing.incremental import index_extracted_document
from backend.ingestion.dom_listing import parse_listing_html
from backend.ingestion.downloader import download_pdf
from backend.ingestion.metadata import SourceDocument
from backend.ingestion.pdf_extractor import extract_pdf
from backend.ingestion.pmb_proxy import build_pmb_client
from backend.paths import EXTRACTED_DIR, RAW_DIR
from scripts.harvest_dom import DEFAULT_TIMEOUT, fetch_listing


def _discover_months(
    *,
    from_year: int,
    to_year: int,
    http_first: bool = False,
    delay: float = 0.2,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    now = datetime.now(timezone.utc)
    by_id: dict[str, dict[str, Any]] = {}
    failures: list[dict[str, Any]] = []
    months_counts: dict[str, int] = {}

    for year in range(from_year, to_year + 1):
        max_month = now.month if year == now.year else 12
        for month in range(1, max_month + 1):
            html, meta = fetch_listing(year, month, http_first=http_first)
            ym = f"{year}-{month:02d}"
            if html is None:
                failures.append({"year": year, "month": month, "error": meta})
                months_counts[ym] = -1
                continue
            parsed = parse_listing_html(html, listing_year=year, listing_month=month)
            months_counts[ym] = len(parsed)
            for item in parsed:
                cat = item.to_catalog_item()
                by_id[cat["document_id"]] = cat
            time.sleep(delay)

    return list(by_id.values()), failures, months_counts


def _finalize_sqlite_for_archive(target_db: Path, *, compact: bool = True) -> None:
    conn = connect(target_db)
    try:
        if compact:
            # name_mentions duplica o índice invertido que chunks_fts já oferece (~45% do tamanho do .db).
            conn.execute("DELETE FROM name_mentions")
            conn.execute("DROP INDEX IF EXISTS idx_name_mentions_token")
            conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA optimize")
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.commit()
        if compact:
            conn.execute("VACUUM")
    finally:
        conn.close()


def run_cloud_harvest(
    *,
    from_year: int,
    to_year: int,
    max_docs: int,
    delay: float = 0.35,
    http_first: bool = False,
    oldest_first: bool = False,
    keep_files: bool = False,
    compact: bool = True,
) -> dict[str, Any]:
    target_db = db_path()
    conn = connect(target_db)
    try:
        init_schema(conn)
        known = {
            str(r["document_id"])
            for r in conn.execute("SELECT document_id FROM documents").fetchall()
        }
    finally:
        conn.close()

    total_before = len(known)
    discovered, listing_failures, months_counts = _discover_months(
        from_year=from_year,
        to_year=to_year,
        http_first=http_first,
    )

    missing = [d for d in discovered if d["document_id"] not in known]
    missing.sort(
        key=lambda d: (d.get("publication_date") or "", d["document_id"]),
        reverse=not oldest_first,
    )
    queue = missing[:max_docs] if max_docs > 0 else missing

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)

    indexed: list[str] = []
    errors: list[dict[str, str]] = []

    conn = connect(target_db)
    try:
        init_schema(conn)
        with build_pmb_client(timeout=DEFAULT_TIMEOUT, follow_redirects=True) as client:
            for idx, item in enumerate(queue, start=1):
                doc_id = item["document_id"]
                source = SourceDocument(
                    document_id=doc_id,
                    publication_date=item["publication_date"],
                    source_url=item["source_url"],
                    edition=item.get("edition"),
                    edition_label=item.get("edition_label"),
                    role="catalog",
                )
                pdf_path = RAW_DIR / source.filename
                extracted_path = EXTRACTED_DIR / f"{doc_id}.json"
                try:
                    rec = download_pdf(source, client=client, raw_dir=RAW_DIR)
                    doc = extract_pdf(pdf_path, source, sha256=rec.get("sha256"))
                    extracted_path.write_text(
                        json.dumps(doc, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                    index_extracted_document(
                        doc_id,
                        conn=conn,
                        include_name_mentions=not compact,
                    )
                    conn.commit()
                    indexed.append(doc_id)
                    if idx % 10 == 0 or idx == len(queue):
                        print(
                            json.dumps(
                                {
                                    "progress": f"{idx}/{len(queue)}",
                                    "indexed": len(indexed),
                                    "failed": len(errors),
                                    "last": doc_id,
                                }
                            ),
                            flush=True,
                        )
                except Exception as exc:  # noqa: BLE001
                    conn.rollback()
                    errors.append({"document_id": doc_id, "error": str(exc)})
                finally:
                    if not keep_files:
                        pdf_path.unlink(missing_ok=True)
                        extracted_path.unlink(missing_ok=True)
                time.sleep(delay)

        total_after = int(
            conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"] or 0
        )
    finally:
        conn.close()

    _finalize_sqlite_for_archive(target_db, compact=compact)

    return {
        "at": datetime.now(timezone.utc).isoformat(),
        "range": f"{from_year}-{to_year}",
        "compact": compact,
        "total_docs_before": total_before,
        "discovered": len(discovered),
        "missing_total": len(missing),
        "queued": len(queue),
        "newly_indexed": len(indexed),
        "failed_count": len(errors),
        "listing_failures_count": len(listing_failures),
        "months_discovered": months_counts,
        "total_docs_after": total_after,
        "sample_indexed": indexed[:10],
        "sample_errors": errors[:10],
        "sample_listing_failures": listing_failures[:10],
    }


def main() -> None:
    current_year = datetime.now(timezone.utc).year
    parser = argparse.ArgumentParser(
        description="Coleta e indexação incremental na nuvem para oficio_claro.db"
    )
    parser.add_argument("--from-year", type=int, default=current_year)
    parser.add_argument("--to-year", type=int, default=current_year)
    parser.add_argument("--max-docs", type=int, default=40)
    parser.add_argument("--delay", type=float, default=0.35)
    parser.add_argument("--http-first", action="store_true")
    parser.add_argument("--oldest-first", action="store_true")
    parser.add_argument("--keep-files", action="store_true")
    parser.add_argument("--no-compact", action="store_true")
    args = parser.parse_args()

    summary = run_cloud_harvest(
        from_year=args.from_year,
        to_year=args.to_year,
        max_docs=args.max_docs,
        delay=args.delay,
        http_first=args.http_first,
        oldest_first=args.oldest_first,
        keep_files=args.keep_files,
        compact=not args.no_compact,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if summary["discovered"] == 0 and summary["listing_failures_count"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
