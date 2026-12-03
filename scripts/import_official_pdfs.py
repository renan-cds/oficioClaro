#!/usr/bin/env python3
"""Registra PDFs oficiais fornecidos localmente (sem download do portal)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.downloader import is_pdf, save_manifest, sha256_file, load_manifest
from backend.ingestion.metadata import load_sources
from backend.paths import RAW_DIR


def _guess_document_id(path: Path) -> str | None:
    name = path.name.lower()
    if "20170314" in name and "2803" in name:
        return "dom_20170314_2803"
    if "20230914" in name and "3745" in name:
        return "dom_20230914_3745"
    if "20240203" in name and "3800" in name:
        return "dom_20240203_3800"
    return None


def import_pdfs(paths: list[Path], *, raw_dir: Path | None = None) -> dict:
    target = raw_dir or RAW_DIR
    target.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(target)
    manifest.pop("fixture_mode", None)
    manifest.setdefault("documents", {})

    imported: list[dict] = []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
        data = path.read_bytes()
        if not is_pdf(data):
            raise ValueError(f"Não é PDF: {path}")

        doc_id = _guess_document_id(path)
        if not doc_id:
            raise ValueError(f"Não foi possível mapear document_id: {path.name}")

        source = next(s for s in load_sources() if s.document_id == doc_id)
        dest = target / source.filename
        shutil.copy2(path, dest)
        digest = sha256_file(dest)
        record = {
            "document_id": doc_id,
            "role": source.role,
            "publication_type": source.publication_type,
            "edition": source.edition,
            "edition_label": source.edition_label,
            "publication_date": source.publication_date,
            "source_url": source.source_url,
            "sha256": digest,
            "bytes": dest.stat().st_size,
            "local_path": str(dest),
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "status": "imported",
            "import_source": str(path),
        }
        manifest["documents"][doc_id] = record
        imported.append(record)

    save_manifest(manifest, target)
    return {"imported": imported, "fixture_mode": False}


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa PDFs oficiais dos casos-ouro.")
    parser.add_argument(
        "pdfs",
        nargs="*",
        type=Path,
        help="Caminhos dos PDFs (3 casos-ouro).",
    )
    args = parser.parse_args()
    paths = args.pdfs
    if not paths:
        paths = [
            Path("/home/ubuntu/.cursor/projects/workspace/uploads/do-20170314-ed2803_261202_222151_e64d.pdf"),
            Path("/home/ubuntu/.cursor/projects/workspace/uploads/do-20230914-ed3745_261202_222139_1c05.pdf"),
            Path("/home/ubuntu/.cursor/projects/workspace/uploads/do-20240203-ed3800_261202_222125_cdc7.pdf"),
        ]
    result = import_pdfs(paths)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()