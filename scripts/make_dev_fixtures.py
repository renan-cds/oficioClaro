#!/usr/bin/env python3
"""
Gera PDFs mínimos de desenvolvimento quando o portal oficial estiver inacessível.

IMPORTANTE:
- Estes arquivos NÃO substituem os PDFs oficiais.
- Servem apenas para validar o pipeline local (extração, chunking, FTS5, citação).
- Em demonstração pública, use sempre os PDFs baixados de www2.bauru.sp.gov.br.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.downloader import save_manifest, sha256_file
from backend.ingestion.metadata import load_sources
from backend.paths import RAW_DIR

# Textos sintéticos posicionados nas páginas dos casos-ouro.
PAGE_TEXT: dict[str, dict[int, str]] = {
    "dom_20230914_3745": {
        2: (
            "DECRETO MUNICIPAL Nº 17.052/2023\n"
            "De 13 de setembro de 2023.\n\n"
            "Nomeia membros do Conselho Municipal de Saúde, gestão 2023/2025, "
            "para confirmar a data da posse e o início do exercício.\n\n"
            "O Prefeito Municipal de Bauru, no uso de suas atribuições legais, "
            "nomeia os integrantes do Conselho Municipal de Saúde."
        )
    },
    "dom_20240203_3800": {
        14: (
            "PORTARIA GS Nº 87/2024\n"
            "De 02 de fevereiro de 2024.\n\n"
            "Constitui a Sala de Situação das Arboviroses no âmbito da "
            "Secretaria Municipal de Saúde de Bauru, para atualização cadastral "
            "dos representantes da comissão na unidade.\n\n"
            "A Secretaria de Saúde institui a Sala de Situação das Arboviroses."
        )
    },
    "dom_20170314_2803": {
        1: (
            "DECRETO MUNICIPAL Nº 13.355/2017\n"
            "De 13 de março de 2017.\n\n"
            "Regulamenta o Sistema de Negociação Permanente, base da Mesa "
            "Setorial da Saúde, no município de Bauru.\n\n"
            "Fica instituído o Sistema de Negociação Permanente e a Mesa Setorial."
        )
    },
}


def build_pdf(path: Path, page_count: int, page_texts: dict[int, str]) -> None:
    doc = fitz.open()
    for page_number in range(1, page_count + 1):
        page = doc.new_page()
        text = page_texts.get(
            page_number,
            f"Página {page_number} — fixture de desenvolvimento Ofício Claro (Bauru).",
        )
        page.insert_text((50, 72), text, fontsize=11)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"documents": {}, "fixture_mode": True}
    for source in load_sources():
        page_count = source.expected_page_count or 1
        path = RAW_DIR / source.filename
        build_pdf(path, page_count, PAGE_TEXT.get(source.document_id, {}))
        digest = sha256_file(path)
        manifest["documents"][source.document_id] = {
            "document_id": source.document_id,
            "edition": source.edition,
            "publication_date": source.publication_date,
            "source_url": source.source_url,
            "sha256": digest,
            "bytes": path.stat().st_size,
            "local_path": str(path),
            "collected_at": "fixture",
            "status": "fixture",
            "warning": "PDF sintético para desenvolvimento; não é o arquivo oficial.",
        }
        print(f"fixture: {path} ({page_count} páginas)")
    save_manifest(manifest, RAW_DIR)
    print(json.dumps({"status": "ok", "mode": "fixture"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
