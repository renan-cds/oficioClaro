"""Indexação incremental de um documento (evita OOM do rebuild completo)."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from backend.indexing.database import (
    connect,
    db_path,
    init_schema,
    insert_chunks,
    insert_identifiers,
    upsert_document,
)
from backend.indexing.name_index import replace_name_mentions_for_document
from backend.ingestion.metadata import SourceDocument, parse_do_filename
from backend.ingestion.pdf_extractor import extract_pdf
from backend.paths import EXTRACTED_DIR, RAW_DIR
from backend.processing.chunker import chunk_document
from backend.processing.identifiers import identifiers_for_document

_DO_FILE_RE = re.compile(
    r"do_(\d{8})_(?:especial_)?(\d+)\.pdf$", re.IGNORECASE
)


def source_from_raw_pdf(pdf_path: Path) -> SourceDocument:
    name = pdf_path.name
    parsed = parse_do_filename(name)
    # URL canônica PMB
    yyyy, mm = parsed.publication_date[0:4], parsed.publication_date[5:7]
    if parsed.edition_label and parsed.edition_label.startswith("especial_"):
        label = parsed.edition_label.replace("especial_", "")
        url = (
            f"https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/"
            f"{yyyy}/{mm}/do_{parsed.publication_date.replace('-', '')}"
            f"_especial_{label}.pdf"
        )
    else:
        url = (
            f"https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/"
            f"{yyyy}/{mm}/do_{parsed.publication_date.replace('-', '')}"
            f"_{parsed.edition}.pdf"
        )
    return SourceDocument(
        document_id=parsed.document_id,
        publication_date=parsed.publication_date,
        source_url=url,
        publication_type="DO",
        role="catalog",
        edition=parsed.edition,
        edition_label=parsed.edition_label,
    )


def extract_orphan_pdf(pdf_path: Path) -> dict[str, Any]:
    source = source_from_raw_pdf(pdf_path)
    document = extract_pdf(pdf_path, source)
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)
    out = EXTRACTED_DIR / f"{source.document_id}.json"
    out.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"document_id": source.document_id, "pages": document["page_count"], "path": str(out)}


def index_extracted_document(
    document_id: str,
    *,
    conn: sqlite3.Connection | None = None,
    include_name_mentions: bool = True,
) -> dict[str, Any]:
    path = EXTRACTED_DIR / f"{document_id}.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    document = json.loads(path.read_text(encoding="utf-8"))
    chunks = chunk_document(document)
    owns = conn is None
    db = conn or connect(db_path())
    try:
        init_schema(db)
        # Limpa chunks antigos deste doc (FTS + tabela)
        rows = db.execute(
            "SELECT chunk_id, rowid FROM chunks WHERE document_id = ?",
            (document_id,),
        ).fetchall()
        for row in rows:
            db.execute("DELETE FROM chunks_fts WHERE rowid = ?", (row["rowid"],))
            db.execute("DELETE FROM chunks WHERE chunk_id = ?", (row["chunk_id"],))
        upsert_document(db, document)
        inserted = insert_chunks(db, chunks)
        idents = list(identifiers_for_document(document))
        db.execute("DELETE FROM identifiers WHERE document_id = ?", (document_id,))
        insert_identifiers(db, idents)
        mentions = (
            replace_name_mentions_for_document(
                db, document_id, list(document.get("pages") or [])
            )
            if include_name_mentions
            else 0
        )
        if owns:
            db.commit()
        return {
            "status": "ok",
            "document_id": document_id,
            "chunks": inserted,
            "identifiers": len(idents),
            "name_mentions": mentions,
        }
    finally:
        if owns:
            db.close()


def list_orphan_raw_pdfs() -> list[Path]:
    extracted = {p.stem for p in EXTRACTED_DIR.glob("*.json")}
    out: list[Path] = []
    for pdf in sorted(RAW_DIR.glob("do_*.pdf")):
        try:
            doc_id = parse_do_filename(pdf.name).document_id
        except Exception:  # noqa: BLE001
            continue
        if doc_id not in extracted:
            out.append(pdf)
    # Também nomes já no padrão dom_*.pdf no raw
    for pdf in sorted(RAW_DIR.glob("dom_*.pdf")):
        if pdf.stem not in extracted:
            out.append(pdf)
    return out


def ingest_orphans(
    *,
    limit: int = 30,
    years: list[str] | None = None,
) -> dict[str, Any]:
    """Extrai + indexa PDFs órfãos (não extraídos), um a um."""
    orphans = list_orphan_raw_pdfs()
    if years:
        filtered: list[Path] = []
        for pdf in orphans:
            name = pdf.name
            if any(y in name for y in years):
                filtered.append(pdf)
        orphans = filtered
    done: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for pdf in orphans[:limit]:
        try:
            # Normaliza nome do arquivo para do_*.pdf se veio como dom_*.pdf
            if pdf.name.startswith("dom_"):
                # extract via document_id stem
                from backend.ingestion.downloader import sha256_file

                # Cria SourceDocument a partir do stem
                m = re.match(
                    r"dom_(\d{8})_(?:especial_)?(\w+)\.pdf$", pdf.name, re.I
                )
                if not m:
                    raise ValueError(f"nome órfão inválido: {pdf.name}")
                # Reusa parse via do_ filename
                date_raw, rest = m.group(1), m.group(2)
                if pdf.name.lower().find("especial") >= 0:
                    do_name = f"do_{date_raw}_especial_{rest}.pdf"
                else:
                    do_name = f"do_{date_raw}_{rest}.pdf"
                source = source_from_raw_pdf(Path(do_name))
                document = extract_pdf(pdf, source, sha256=sha256_file(pdf))
                EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)
                (EXTRACTED_DIR / f"{source.document_id}.json").write_text(
                    json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                info = {"document_id": source.document_id, "pages": document["page_count"]}
            else:
                info = extract_orphan_pdf(pdf)
            indexed = index_extracted_document(info["document_id"])
            done.append({**info, **indexed})
        except Exception as exc:  # noqa: BLE001
            errors.append({"file": pdf.name, "error": str(exc)})
    return {
        "status": "ok",
        "processed": len(done),
        "errors": errors,
        "remaining_orphans": max(0, len(orphans) - limit),
        "documents": done,
    }
