"""Parse listagens públicas do Diário Oficial (ASP.NET) em links PDF DO."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urljoin

from backend.ingestion.metadata import ParsedDOFilename, parse_do_filename

PORTAL_HOST = "https://www2.bauru.sp.gov.br"
PDF_BASE = f"{PORTAL_HOST}/arquivos/sist_diariooficial"

DO_HREF_RE = re.compile(
    r"(?:href=['\"])(?P<href>[^'\"]*sist_diariooficial[^'\"]+\.pdf)",
    re.IGNORECASE,
)
LINE_RE = re.compile(
    r"(?P<day>\d{2})/(?P<month>\d{2})/(?P<year>\d{4})\s*:\s*"
    r"(?P<label>(?:Especial\s+(?P<special>\d+)|(?P<edition>[\d\.]+)))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DiscoveredDO:
    document_id: str
    publication_date: str
    source_url: str
    edition: int | None
    edition_label: str | None
    listing_year: int | None = None
    listing_month: int | None = None

    def to_catalog_item(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "role": "catalog",
            "publication_type": "DO",
            "edition": self.edition,
            "edition_label": self.edition_label,
            "publication_date": self.publication_date,
            "source_url": self.source_url,
            "golden_case": None,
        }


def _edition_int(raw: str) -> int:
    digits = re.sub(r"\D", "", raw)
    return int(digits) if digits else 0


def _build_url(pub_date: str, *, edition: int | None, edition_label: str | None) -> str:
    y, m, d = pub_date.split("-")
    ymd = f"{y}{m}{d}"
    if edition_label:
        suffix = edition_label.replace("especial_", "")
        filename = f"do_{ymd}_especial_{suffix}.pdf"
    else:
        filename = f"do_{ymd}_{edition}.pdf"
    return f"{PDF_BASE}/{y}/{m}/{filename}"


def discoveries_from_hrefs(html: str) -> list[DiscoveredDO]:
    found: list[DiscoveredDO] = []
    seen: set[str] = set()
    for match in DO_HREF_RE.finditer(html):
        href = match.group("href")
        url = urljoin(PORTAL_HOST, href)
        name = url.rsplit("/", 1)[-1]
        try:
            parsed = parse_do_filename(name)
        except Exception:  # noqa: BLE001
            continue
        if parsed.document_id in seen:
            continue
        seen.add(parsed.document_id)
        found.append(
            DiscoveredDO(
                document_id=parsed.document_id,
                publication_date=parsed.publication_date,
                source_url=url,
                edition=parsed.edition,
                edition_label=parsed.edition_label,
            )
        )
    return found


def discoveries_from_lines(html: str) -> list[DiscoveredDO]:
    found: list[DiscoveredDO] = []
    seen: set[str] = set()
    for match in LINE_RE.finditer(html):
        pub = f"{match.group('year')}-{match.group('month')}-{match.group('day')}"
        if match.group("special"):
            label = f"especial_{match.group('special')}"
            edition = None
            edition_label = label
        else:
            edition = _edition_int(match.group("edition") or "")
            edition_label = None
        url = _build_url(pub, edition=edition, edition_label=edition_label)
        name = url.rsplit("/", 1)[-1]
        parsed: ParsedDOFilename = parse_do_filename(name)
        if parsed.document_id in seen:
            continue
        seen.add(parsed.document_id)
        found.append(
            DiscoveredDO(
                document_id=parsed.document_id,
                publication_date=parsed.publication_date,
                source_url=url,
                edition=parsed.edition,
                edition_label=parsed.edition_label,
            )
        )
    return found


def parse_listing_html(
    html: str,
    *,
    listing_year: int | None = None,
    listing_month: int | None = None,
) -> list[DiscoveredDO]:
    """Combina hrefs explícitos e linhas `DD/MM/AAAA : edição`."""
    merged: dict[str, DiscoveredDO] = {}
    for item in discoveries_from_hrefs(html) + discoveries_from_lines(html):
        if item.document_id not in merged:
            merged[item.document_id] = DiscoveredDO(
                **{
                    **item.__dict__,
                    "listing_year": listing_year,
                    "listing_month": listing_month,
                }
            )
    return sorted(merged.values(), key=lambda d: d.publication_date, reverse=True)


def listing_url(
    year: int,
    month: int,
    *,
    use_https: bool = True,
    zero_pad: bool = True,
) -> str:
    scheme = "https" if use_https else "http"
    month_str = f"{month:02d}" if zero_pad else str(month)
    return (
        f"{scheme}://www2.bauru.sp.gov.br/juridico/diariooficial.aspx"
        f"?a={year}&m={month_str}"
    )