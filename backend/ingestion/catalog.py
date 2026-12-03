"""Catálogo dinâmico de edições DO descobertas fora do sources.json fixo."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.ingestion.metadata import SourceDocument, load_sources
from backend.paths import DATA_DIR, SOURCES_PATH

CATALOG_DIR = DATA_DIR / "catalog"
INVENTORY_PATH = CATALOG_DIR / "dom_inventory.json"


def _catalog_path(path: Path | None = None) -> Path:
    return path or INVENTORY_PATH


def load_inventory(path: Path | None = None) -> dict[str, Any]:
    target = _catalog_path(path)
    if not target.exists():
        return {"documents": [], "updated_at": None}
    return json.loads(target.read_text(encoding="utf-8"))


def save_inventory(payload: dict[str, Any], path: Path | None = None) -> Path:
    target = _catalog_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload["updated_at"] = datetime.now(timezone.utc).isoformat()
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def merge_discoveries(
    new_items: list[dict[str, Any]],
    *,
    path: Path | None = None,
) -> dict[str, Any]:
    inventory = load_inventory(path)
    by_id: dict[str, dict[str, Any]] = {
        item["document_id"]: item for item in inventory.get("documents", [])
    }
    for item in new_items:
        doc_id = item["document_id"]
        existing = by_id.get(doc_id)
        if existing:
            existing.update({k: v for k, v in item.items() if v is not None})
        else:
            by_id[doc_id] = dict(item)
    merged = {
        "municipality": "Bauru",
        "publication_type": "DO",
        "documents": sorted(by_id.values(), key=lambda d: d["document_id"]),
        "count": len(by_id),
    }
    save_inventory(merged, path)
    return merged


def catalog_to_sources(path: Path | None = None) -> list[SourceDocument]:
    inventory = load_inventory(path)
    documents: list[SourceDocument] = []
    for item in inventory.get("documents", []):
        documents.append(
            SourceDocument(
                document_id=item["document_id"],
                publication_type=item.get("publication_type", "DO"),
                role=item.get("role", "catalog"),
                edition=item.get("edition"),
                edition_label=item.get("edition_label"),
                publication_date=item["publication_date"],
                source_url=item["source_url"],
                expected_page_count=item.get("expected_page_count"),
                golden_case=item.get("golden_case"),
                notes=item.get("notes"),
            )
        )
    return documents


def load_all_sources(*, include_catalog: bool = True) -> list[SourceDocument]:
    """Casos-ouro fixos + catálogo descoberto (sem duplicar document_id)."""
    base = load_sources()
    if not include_catalog:
        return base
    seen = {s.document_id for s in base}
    merged = list(base)
    for item in catalog_to_sources():
        if item.document_id in seen:
            continue
        seen.add(item.document_id)
        merged.append(item)
    return merged


def export_merged_sources(path: Path | None = None) -> Path:
    """Gera data/sources_merged.json para o pipeline em lote."""
    target = path or (DATA_DIR / "sources_merged.json")
    base = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    inventory = load_inventory()
    by_id = {d["document_id"]: d for d in base.get("documents", [])}
    for item in inventory.get("documents", []):
        by_id.setdefault(item["document_id"], item)
    payload = {**base, "documents": list(by_id.values())}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target