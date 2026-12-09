"""Busca lexical com SQLite FTS5."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.indexing.database import connect, db_path
from backend.retrieval.ranking import question_terms

TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ0-9]+")
FTS_SPECIAL = re.compile(r'[^\w]+', re.UNICODE)


def _norm_text(value: str) -> str:
    return (
        value.lower()
        .replace("á", "a")
        .replace("ã", "a")
        .replace("â", "a")
        .replace("é", "e")
        .replace("ê", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ô", "o")
        .replace("õ", "o")
        .replace("ú", "u")
        .replace("ç", "c")
    )


def _append_like_candidates(
    db: sqlite3.Connection,
    results: list[dict[str, Any]],
    *,
    pattern: str,
    municipality: str | None,
    base_score: float,
    row_limit: int = 20,
) -> None:
    seen = {item["chunk_id"] for item in results}
    params: list[Any] = [pattern]
    where = "lower(c.text) LIKE ?"
    if municipality:
        where += " AND c.municipality = ?"
        params.append(municipality)
    rows = db.execute(
        f"""
        SELECT
            c.chunk_id, c.document_id, c.municipality, c.edition,
            c.publication_date, c.page_number, c.text, c.source_url,
            c.extraction_method, c.act_type, c.act_number, c.department,
            c.metadata_confidence, c.edition_label, c.publication_type,
            d.page_count
        FROM chunks c
        JOIN documents d ON d.document_id = c.document_id
        WHERE {where}
        LIMIT ?
        """,
        [*params, row_limit],
    ).fetchall()
    for row in rows:
        item = dict(row)
        cid = item["chunk_id"]
        if cid in seen:
            continue
        seen.add(cid)
        item["score"] = base_score
        item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
        results.append(item)


def _sanitize_token(token: str) -> str:
    """Remove caracteres que quebram a sintaxe FTS5 (pontos, barras, etc.)."""
    cleaned = FTS_SPECIAL.sub(" ", token).strip()
    parts = [part for part in cleaned.split() if len(part) > 1]
    return " ".join(parts)


ACT_NUMBER_IN_QUERY = re.compile(
    r"\b(\d+[.\d]*/\d{4}|\d{4,}/\d{4}|\d+\.\d+)\b",
    re.IGNORECASE,
)


def _phrase_hints(question: str) -> list[str]:
    tokens = [t.lower() for t in TOKEN_RE.findall(question) if len(t) > 2]
    phrases: list[str] = []
    for width in (3, 4, 5, 6):
        for index in range(0, max(0, len(tokens) - width + 1)):
            phrase = " ".join(tokens[index : index + width])
            if len(phrase) >= 18:
                phrases.append(phrase)
    return sorted(set(phrases), key=len, reverse=True)[:12]


def _rerank_results(question: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prioriza co-ocorrência de termos e números de ato citados na pergunta."""
    terms = question_terms(question)
    act_nums = ACT_NUMBER_IN_QUERY.findall(question)
    phrases = _phrase_hints(question)
    for item in results:
        blob = (item.get("text") or "").lower()
        act = (item.get("act_number") or "").lower()
        bonus = 0.0
        if terms:
            hits = sum(1 for term in terms if term in blob)
            bonus += hits * hits * 0.55
            if hits >= max(3, len(terms) // 3):
                bonus += hits * 1.5
        for phrase in phrases:
            if phrase in blob:
                bonus += min(40.0, 8.0 + len(phrase) * 0.45)
                break
        for number in act_nums:
            stem = number.split("/")[0].lower()
            if stem in blob or stem in act or number.lower() in blob:
                bonus += 12.0
        if "decreto" in blob and ("nomeia" in blob or "nomeação" in question.lower()):
            bonus += 6.0
        if "nomeia" in blob and "conselho municipal" in blob:
            bonus += 55.0
        if item.get("act_number"):
            bonus += 10.0
            for number in act_nums:
                stem = number.split("/")[0].lower()
                if stem in (item.get("act_number") or "").lower():
                    bonus += 18.0
                    break
        item["score"] = float(item.get("score") or 0.0) + bonus
    results.sort(key=lambda row: float(row.get("score") or 0.0), reverse=True)
    return results


def _fts_query(question: str) -> str:
    from backend.retrieval.match_policy import (
        CHAT_NOISE,
        GENERIC_LEGAL,
        STOPWORDS,
        legal_stem,
        normalize,
    )

    raw_tokens = TOKEN_RE.findall(question)
    useful: list[str] = []
    prefixes: list[str] = []
    for token in raw_tokens:
        cleaned = _sanitize_token(token)
        if len(cleaned) <= 2:
            continue
        norm = normalize(cleaned)
        if norm in STOPWORDS or norm in CHAT_NOISE:
            continue
        # Aspas simples protegem acentos/tokens compostos no MATCH.
        useful.append(f'"{cleaned}"' if " " in cleaned else cleaned)
        # B4: stems jurídicos (exoneração → exoner*) no FTS5.
        if norm in GENERIC_LEGAL or legal_stem(norm) != norm:
            stem = legal_stem(norm)
            if len(stem) >= 5:
                prefixes.append(f"{stem}*")
    if not useful:
        return ""
    # OR aumenta recall; NEAR prioriza nome/frase com tokens próximos.
    # Sintaxe FTS5: NEAR(token token …, N) — NEAR/N é inválido e quebra o MATCH.
    parts: list[str] = []
    if len(useful) >= 2:
        near_terms = " ".join(useful[:6])
        parts.append(f"NEAR({near_terms}, 20)")
    parts.append("(" + " OR ".join(useful) + ")")
    for pref in dict.fromkeys(prefixes):
        parts.append(pref)
    return " OR ".join(parts)


def search_lexical(
    question: str,
    *,
    limit: int = 10,
    municipality: str | None = "Bauru",
    edition: int | None = None,
    year: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Retorna chunks ranqueados por relevância FTS5 (bm25 rank)."""
    owns_conn = conn is None
    db = conn or connect(db_path())
    try:
        query = _fts_query(question)
        if not query:
            return []

        clauses = ["chunks_fts MATCH ?"]
        params: list[Any] = [query]

        if municipality:
            clauses.append("c.municipality = ?")
            params.append(municipality)
        if edition is not None:
            clauses.append("c.edition = ?")
            params.append(edition)
        if year:
            clauses.append("c.publication_date LIKE ?")
            params.append(f"{year}%")

        sql = f"""
            SELECT
                c.chunk_id,
                c.document_id,
                c.municipality,
                c.edition,
                c.publication_date,
                c.page_number,
                c.text,
                c.source_url,
                c.extraction_method,
                c.act_type,
                c.act_number,
                c.department,
                c.metadata_confidence,
                c.edition_label,
                c.publication_type,
                d.page_count,
                bm25(chunks_fts) AS rank
            FROM chunks_fts
            JOIN chunks c ON c.rowid = chunks_fts.rowid
            JOIN documents d ON d.document_id = c.document_id
            WHERE {" AND ".join(clauses)}
            ORDER BY rank
            LIMIT ?
        """
        fetch_limit = max(limit * 8, 80)
        params.append(fetch_limit)
        rows = db.execute(sql, params).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["score"] = -float(item.pop("rank"))
            item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
            results.append(item)

        qnorm = _norm_text(question)
        if "conselho" in qnorm and "saude" in qnorm:
            _append_like_candidates(
                db,
                results,
                pattern="%nomeia%conselho%municipal%de%saude%",
                municipality=municipality,
                base_score=45.0,
            )
        if "arbovirose" in qnorm or "sala de situação" in qnorm:
            _append_like_candidates(
                db,
                results,
                pattern="%sala de situa%arboviro%",
                municipality=municipality,
                base_score=45.0,
            )
        if "negocia" in qnorm and "permanente" in qnorm:
            _append_like_candidates(
                db,
                results,
                pattern="%negoci%permanente%",
                municipality=municipality,
                base_score=45.0,
            )

        stripped = question.strip()
        if stripped.isdigit() and len(stripped) >= 4 and edition is None:
            _append_like_candidates(
                db,
                results,
                pattern=f"%{stripped}%",
                municipality=municipality,
                base_score=32.0,
                row_limit=48,
            )

        phrase_hints = _phrase_hints(question)
        for phrase in phrase_hints[:3]:
            if len(phrase) < 20:
                continue
            seen = {item["chunk_id"] for item in results}
            filter_clauses = []
            filter_params: list[Any] = []
            if municipality:
                filter_clauses.append("c.municipality = ?")
                filter_params.append(municipality)
            where_extra = f" AND {' AND '.join(filter_clauses)}" if filter_clauses else ""
            like_sql = f"""
                SELECT
                    c.chunk_id, c.document_id, c.municipality, c.edition,
                    c.publication_date, c.page_number, c.text, c.source_url,
                    c.extraction_method, c.act_type, c.act_number, c.department,
                    c.metadata_confidence, c.edition_label, c.publication_type,
                    d.page_count
                FROM chunks c
                JOIN documents d ON d.document_id = c.document_id
                WHERE lower(c.text) LIKE ?{where_extra}
                LIMIT 16
            """
            for row in db.execute(like_sql, [f"%{phrase}%", *filter_params]).fetchall():
                item = dict(row)
                cid = item["chunk_id"]
                if cid in seen:
                    continue
                seen.add(cid)
                item["score"] = 25.0
                item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
                results.append(item)

        act_nums = ACT_NUMBER_IN_QUERY.findall(question)
        if act_nums:
            seen = {item["chunk_id"] for item in results}
            filter_clauses = []
            filter_params: list[Any] = []
            if municipality:
                filter_clauses.append("c.municipality = ?")
                filter_params.append(municipality)
            if edition is not None:
                filter_clauses.append("c.edition = ?")
                filter_params.append(edition)
            if year:
                filter_clauses.append("c.publication_date LIKE ?")
                filter_params.append(f"{year}%")
            where_extra = f" AND {' AND '.join(filter_clauses)}" if filter_clauses else ""

            for number in dict.fromkeys(act_nums):
                stem = number.split("/")[0]
                like_sql = f"""
                    SELECT
                        c.chunk_id, c.document_id, c.municipality, c.edition,
                        c.publication_date, c.page_number, c.text, c.source_url,
                        c.extraction_method, c.act_type, c.act_number, c.department,
                        c.metadata_confidence, c.edition_label, c.publication_type,
                        d.page_count
                    FROM chunks c
                    JOIN documents d ON d.document_id = c.document_id
                    WHERE (c.text LIKE ? OR c.act_number LIKE ?){where_extra}
                    LIMIT 12
                """
                like_params = [f"%{stem}%", f"%{stem}%", *filter_params]
                for row in db.execute(like_sql, like_params).fetchall():
                    item = dict(row)
                    cid = item["chunk_id"]
                    if cid in seen:
                        continue
                    seen.add(cid)
                    item["score"] = 20.0
                    item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
                    results.append(item)

        results = _rerank_results(question, results)
        return results[:limit]
    finally:
        if owns_conn:
            db.close()
