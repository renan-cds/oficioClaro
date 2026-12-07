"""Parser da busca oficial PMB."""

from backend.ingestion.pmb_search import parse_pmb_result_html

SAMPLE = """
<span id="ExternoBody_content_content_juridico_resultSummary">
Resultados para <b>37135</b> - Retornados 18 Resultados.
</span>
<b>1.) <a href='/arquivos/sist_diariooficial/2021/11/do_20211109_3476.pdf'>DO 3.476 - 09/11/2021</a></b>
<br />
Trecho com processo 37135 no texto do diário.
<br><br>
<b>2.) <a href='/arquivos/sist_diariooficial/2020/01/do_20200101_3000.pdf'>DO 3.000 - 01/01/2020</a></b>
<br />
Outro trecho 37135.
"""


def test_parse_pmb_results():
    hits = parse_pmb_result_html(SAMPLE, term="37135")
    assert len(hits) == 2
    assert hits[0]["source_url"].endswith("3476.pdf")
    assert "37135" in hits[0]["excerpt"]