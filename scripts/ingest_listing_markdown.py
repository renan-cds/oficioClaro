#!/usr/bin/env python3
"""Ingere texto/markdown de listagem DO (ex.: captura WebFetch) no dom_inventory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.catalog import merge_discoveries, load_inventory
from backend.ingestion.dom_listing import parse_listing_html


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--month", type=int, default=None)
    args = parser.parse_args()

    batch: list[dict] = []
    for path in args.files:
        text = path.read_text(encoding="utf-8")
        items = parse_listing_html(text, listing_year=args.year, listing_month=args.month)
        batch.extend([i.to_catalog_item() for i in items])
    inv = merge_discoveries(batch)
    print(
        json.dumps(
            {
                "ingested": len(batch),
                "total": inv.get("count"),
                "path": str(ROOT / "data/catalog/dom_inventory.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()