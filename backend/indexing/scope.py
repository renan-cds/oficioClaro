"""Escopo efetivo do índice para respostas ao usuário."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter

from backend.indexing.database import connect, db_path

PMB_DOM_URL = "https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx"

# Anos que o plano de harvest cobre; lacunas são anos sem PDF indexado aqui.
COVERAGE_EXPECTED_FROM = 2017


def list_indexed_document_ids(conn: sqlite3.Connection | None = None) -> list[str]:
    owns = conn is None
    db = conn or connect(db_path())
    try:
        rows = db.execute(
            "SELECT document_id FROM documents ORDER BY publication_date DESC, document_id"
        ).fetchall()
        return [row["document_id"] for row in rows]
    finally:
        if owns:
            db.close()


def corpus_coverage(conn: sqlite3.Connection | None = None) -> dict[str, object]:
    owns = conn is None
    db = conn or connect(db_path())
    try:
        total = int(
            db.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"] or 0
        )
        if total == 0:
            return {
                "total": 0,
                "years": {},
                "min_date": None,
                "max_date": None,
                "gaps": [],
            }
        year_rows = db.execute(
            """
            SELECT substr(publication_date, 1, 4) AS y, COUNT(*) AS n
            FROM documents
            WHERE publication_date IS NOT NULL AND publication_date != ''
            GROUP BY y
            ORDER BY y
            """
        ).fetchall()
        years = {row["y"]: int(row["n"]) for row in year_rows if row["y"]}
        min_max = db.execute(
            """
            SELECT MIN(publication_date) AS dmin, MAX(publication_date) AS dmax
            FROM documents
            WHERE publication_date IS NOT NULL AND publication_date != ''
            """
        ).fetchone()
        min_date = min_max["dmin"]
        max_date = min_max["dmax"]

        gaps: list[int] = []
        if years:
            y_min = min(int(y) for y in years)
            y_max = max(int(y) for y in years)
            start = max(COVERAGE_EXPECTED_FROM, y_min)
            for year in range(start, y_max + 1):
                if years.get(str(year), 0) == 0:
                    gaps.append(year)

        return {
            "total": total,
            "years": years,
            "min_date": min_date,
            "max_date": max_date,
            "gaps": gaps,
        }
    finally:
        if owns:
            db.close()


def partial_corpus_hint(conn: sqlite3.Connection | None = None) -> str:
    cov = corpus_coverage(conn)
    total = int(cov["total"])
    if total == 0:
        return (
            "Nenhuma edição indexada neste ambiente. "
            f"Consulte o arquivo oficial: {PMB_DOM_URL}"
        )
    gaps = cov["gaps"]
    gap_text = ""
    if gaps:
        gap_text = (
            f" Lacunas de coleta: {', '.join(str(y) for y in gaps)} "
            f"(entre outros intervalos sem PDF espelhado)."
        )
    return (
        f"Índice parcial: {total} edições espelhadas "
        f"({cov['min_date']} a {cov['max_date']}). "
        f"O portal da PMB pode listar mais ocorrências do mesmo termo.{gap_text} "
        f"Arquivo oficial: {PMB_DOM_URL}"
    )


def build_scope_note(conn: sqlite3.Connection | None = None) -> str:
    cov = corpus_coverage(conn)
    total = int(cov["total"])
    if total == 0:
        return f"DOM Bauru — nenhuma edição indexada. Oficial: {PMB_DOM_URL}"

    years: dict[str, int] = cov["years"]  # type: ignore[assignment]
    parts = [f"{year}:{count}" for year, count in sorted(years.items())]
    gap_note = ""
    gaps: list[int] = cov["gaps"]  # type: ignore[assignment]
    if gaps:
        gap_note = f" Sem índice local em {', '.join(str(y) for y in gaps)}."

    return (
        f"DOM Bauru — {total} edições indexadas ({cov['min_date']}–{cov['max_date']}, "
        f"acervo parcial; por ano: {', '.join(parts)}).{gap_note} "
        f"Não substitui a busca no portal oficial ({PMB_DOM_URL})."
    )


def year_counter_from_scope_note(scope_note: str) -> Counter[str]:
    """Utilitário para testes: extrai contagens 'YYYY:n' da nota de escopo."""
    pairs = re.findall(r"(\d{4}):(\d+)", scope_note)
    return Counter({year: int(count) for year, count in pairs})