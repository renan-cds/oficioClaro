from backend.processing.identifiers import extract_from_text


def test_matricula_extracted() -> None:
    rows = extract_from_text("Matrícula nº 123456 — servidor X")
    kinds = {r[0] for r in rows}
    assert "matricula" in kinds
    norms = [r[2] for r in rows if r[0] == "matricula"]
    assert "123456" in norms