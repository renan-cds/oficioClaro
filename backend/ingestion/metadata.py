"""Metadados e identificação de documentos do DOM de Bauru."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.paths import SOURCES_PATH

DOCUMENT_ID_RE = re.compile(
    r"do_(?P<date>\d{8})_(?P<edition>\d+)\.pdf$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SourceDocument:
    document_id: str
    edition: int
    publication_date: str
    source_url: str
    expected_page_count: int | None = None
    golden_case: str | None = None
    notes: str | None = None

    @property
    def filename(self) -> str:
        return f"{self.document_id}.pdf"


def load_sources(path: Path | None = None) -> list[SourceDocument]:
    """Carrega a lista explícita de PDFs da etapa 1."""
    sources_path = path or SOURCES_PATH
    payload = json.loads(sources_path.read_text(encoding="utf-8"))
    documents: list[SourceDocument] = []
    for item in payload["documents"]:
        documents.append(
            SourceDocument(
                document_id=item["document_id"],
                edition=int(item["edition"]),
                publication_date=item["publication_date"],
                source_url=item["source_url"],
                expected_page_count=item.get("expected_page_count"),
                golden_case=item.get("golden_case"),
                notes=item.get("notes"),
            )
        )
    return documents


def document_id_from_url(url: str) -> str | None:
    """Deriva document_id a partir da URL observada do portal."""
    match = DOCUMENT_ID_RE.search(url.rsplit("/", 1)[-1])
    if not match:
        return None
    return f"dom_{match.group('date')}_{match.group('edition')}"


def publication_date_from_document_id(document_id: str) -> str | None:
    """Converte dom_YYYYMMDD_EDICAO em YYYY-MM-DD."""
    parts = document_id.split("_")
    if len(parts) < 3 or len(parts[1]) != 8:
        return None
    raw = parts[1]
    return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"


def source_manifest() -> dict[str, Any]:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
