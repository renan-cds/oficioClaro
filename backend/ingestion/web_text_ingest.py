"""Ingestão de texto extraído off-band (ex.: fetch Cursor) quando o PDF não baixa na VM."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.ingestion.metadata import parse_do_filename, publication_date_from_document_id
from backend.paths import EXTRACTED_DIR

FETCHED_DIR = Path(__file__).resolve().parents[2] / "data" / "catalog" / "fetched_text"

PAGE_BREAK_RE = re.compile(
    r"\n\s*DIÁRIO OFICIAL DE BAURU|\f",
    re.IGNORECASE,
)


def _split_pages(text: str) -> list[str]:
    parts = PAGE_BREAK_RE.split(text)
    pages = [p.strip() for p in parts if p.strip()]
    if len(pages) <= 1 and text.strip():
        return [text.strip()]
    return pages


def ingest_text_file(
    path: Path,
    *,
    document_id: str | None = None,
    source_url: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    body = path.read_text(encoding="utf-8", errors="replace")
    name = path.stem
    if document_id is None:
        document_id = name if name.startswith("dom_") else None
    if not document_id:
        raise ValueError(f"document_id ausente para {path}")

    parts = document_id.split("_")
    if len(parts) >= 3 and parts[0] == "dom" and len(parts[1]) == 8:
        y, m = parts[1][:4], parts[1][4:6]
        if "especial" in document_id:
            fname = f"do_{parts[1]}_especial_{parts[-1]}.pdf"
        else:
            fname = f"do_{parts[1]}_{parts[2]}.pdf"
        url = source_url or (
            f"https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/{y}/{m}/{fname}"
        )
    else:
        url = source_url or ""

    try:
        meta = parse_do_filename(url.rsplit("/", 1)[-1])
    except Exception:  # noqa: BLE001
        pub = publication_date_from_document_id(document_id) or "1970-01-01"
        meta = type(
            "M",
            (),
            {"edition": None, "edition_label": None, "publication_date": pub},
        )()

    pages_text = _split_pages(body)
    pages = [
        {
            "page_number": index,
            "text": page,
            "ocr_required": False,
            "extraction_method": "web_text_fetch",
        }
        for index, page in enumerate(pages_text, start=1)
    ]
    document = {
        "document_id": document_id,
        "municipality": "Bauru",
        "publication_type": "DO",
        "edition": meta.edition,
        "edition_label": getattr(meta, "edition_label", None),
        "publication_date": meta.publication_date,
        "source_url": url,
        "page_count": len(pages),
        "sha256": None,
        "pages": pages,
    }
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)
    out = EXTRACTED_DIR / f"{document_id}.json"
    if out.exists() and not overwrite:
        existing = json.loads(out.read_text(encoding="utf-8"))
        prior_method = (existing.get("pages") or [{}])[0].get("extraction_method")
        if prior_method not in (None, "web_text_fetch") and existing.get("page_count", 0) > len(
            pages
        ):
            return {
                "document_id": document_id,
                "status": "skipped",
                "reason": "extração PDF oficial já presente",
                "output": str(out),
            }
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"document_id": document_id, "status": "ingested", "pages": len(pages), "output": str(out)}


def ingest_all_fetched(*, fetched_dir: Path | None = None) -> list[dict[str, Any]]:
    base = fetched_dir or FETCHED_DIR
    if not base.exists():
        return []
    results: list[dict[str, Any]] = []
    for path in sorted(base.glob("*.txt")):
        try:
            results.append(ingest_text_file(path))
        except Exception as exc:  # noqa: BLE001
            results.append({"path": str(path), "status": "failed", "error": str(exc)})
    return results