"""Metadados e identificação de documentos do DOM de Bauru (tipo DO)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from backend.paths import SOURCES_PATH

DO_ORDINARY_RE = re.compile(
    r"^do_(?P<date>\d{8})_(?P<edition>\d+)\.pdf$",
    re.IGNORECASE,
)
DO_SPECIAL_RE = re.compile(
    r"^do_(?P<date>\d{8})_especial_(?P<label>\d+)\.pdf$",
    re.IGNORECASE,
)

ALLOWED_PUBLICATION_TYPES = frozenset({"DO"})


@dataclass(frozen=True)
class SourceDocument:
    document_id: str
    publication_date: str
    source_url: str
    publication_type: str = "DO"
    role: Literal["golden", "supplement", "catalog"] = "supplement"
    edition: int | None = None
    edition_label: str | None = None
    expected_page_count: int | None = None
    golden_case: str | None = None
    notes: str | None = None

    @property
    def filename(self) -> str:
        return f"{self.document_id}.pdf"

    @property
    def is_golden(self) -> bool:
        return self.role == "golden"


class MetadataParseError(ValueError):
    """Falha ao interpretar metadados de uma publicação DO."""


@dataclass(frozen=True)
class ParsedDOFilename:
    publication_date: str
    document_id: str
    edition: int | None
    edition_label: str | None


def parse_do_filename(filename: str) -> ParsedDOFilename:
    """
    Interpreta nomes oficiais DO: ordinário ou especial.

    Rejeita qualquer outro padrão sem adivinhar edição.
    """
    base = filename.rsplit("/", 1)[-1]
    match = DO_ORDINARY_RE.match(base)
    if match:
        date_raw = match.group("date")
        edition = int(match.group("edition"))
        pub = f"{date_raw[0:4]}-{date_raw[4:6]}-{date_raw[6:8]}"
        return ParsedDOFilename(
            publication_date=pub,
            document_id=f"dom_{date_raw}_{edition}",
            edition=edition,
            edition_label=None,
        )
    match = DO_SPECIAL_RE.match(base)
    if match:
        date_raw = match.group("date")
        label = match.group("label")
        pub = f"{date_raw[0:4]}-{date_raw[4:6]}-{date_raw[6:8]}"
        return ParsedDOFilename(
            publication_date=pub,
            document_id=f"dom_{date_raw}_especial_{label}",
            edition=None,
            edition_label=f"especial_{label}",
        )
    raise MetadataParseError(f"Nome DO não reconhecido: {base!r}")


def document_id_from_url(url: str) -> str | None:
    """Deriva document_id a partir da URL quando o arquivo segue o padrão DO."""
    try:
        return parse_do_filename(url).document_id
    except MetadataParseError:
        return None


def publication_date_from_document_id(document_id: str) -> str | None:
    parts = document_id.split("_")
    if len(parts) < 3 or len(parts[1]) != 8:
        return None
    raw = parts[1]
    return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"


def _edition_from_item(item: dict[str, Any]) -> int | None:
    edition = item.get("edition")
    if edition is None:
        return None
    return int(edition)


def load_sources(path: Path | None = None) -> list[SourceDocument]:
    """Carrega lista explícita; casos-ouro primeiro."""
    sources_path = path or SOURCES_PATH
    payload = json.loads(sources_path.read_text(encoding="utf-8"))
    documents: list[SourceDocument] = []
    for item in payload["documents"]:
        pub_type = item.get("publication_type", "DO")
        if pub_type not in ALLOWED_PUBLICATION_TYPES:
            raise MetadataParseError(
                f"publication_type não suportado: {pub_type!r} ({item.get('document_id')})"
            )
        url_name = item["source_url"].rsplit("/", 1)[-1]
        parsed = parse_do_filename(url_name)
        if parsed.document_id != item["document_id"]:
            raise MetadataParseError(
                f"document_id {item['document_id']!r} não coincide com URL {url_name!r}"
            )
        documents.append(
            SourceDocument(
                document_id=item["document_id"],
                publication_type=pub_type,
                role=item.get("role", "supplement"),
                edition=_edition_from_item(item),
                edition_label=item.get("edition_label"),
                publication_date=item["publication_date"],
                source_url=item["source_url"],
                expected_page_count=item.get("expected_page_count"),
                golden_case=item.get("golden_case"),
                notes=item.get("notes"),
            )
        )
    documents.sort(key=lambda doc: (0 if doc.is_golden else 1, doc.document_id))
    return documents


def source_manifest() -> dict[str, Any]:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))


def format_edition_display(edition: int | None, edition_label: str | None) -> str:
    if edition_label:
        label_num = edition_label.replace("especial_", "")
        return f"edição especial {label_num}"
    if edition is not None:
        return f"edição {edition}"
    return "edição não informada"