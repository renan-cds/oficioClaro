"""Parser das listagens mensais do Diário Oficial."""

from backend.ingestion.dom_listing import parse_listing_html

SAMPLE_HTML = """
<ul>
<li><a href="/arquivos/sist_diariooficial/2023/09/do_20230914_3745.pdf">3745</a></li>
<li>13/11/2026 : Especial 33 - formato .pdf</li>
<li>05/11/2026 : 4.197 - formato .pdf</li>
</ul>
"""


def test_parse_listing_hrefs_and_lines() -> None:
    items = parse_listing_html(SAMPLE_HTML, listing_year=2023, listing_month=9)
    ids = {item.document_id for item in items}
    assert "dom_20230914_3745" in ids
    assert "dom_20261113_especial_33" in ids
    assert "dom_20261105_4197" in ids
    ordinary = next(i for i in items if i.document_id == "dom_20261105_4197")
    assert ordinary.edition == 4197