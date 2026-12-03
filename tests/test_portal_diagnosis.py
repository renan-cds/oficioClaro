from backend.ingestion.portal_diagnosis import classify_url


def test_classify_do_url() -> None:
    url = "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2024/01/do_20240118_3793.pdf"
    assert "do_diario_oficial" in classify_url(url)


def test_classify_contrato() -> None:
    assert "juridico_contratos" in classify_url("https://www2.bauru.sp.gov.br/juridico/contratos.aspx?c=1")