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


def _pattern_to_fts(pattern: str) -> str:
    """Converte padrão LIKE (%tok1%tok2%) em expressão FTS5 indexada (evita full scan)."""
    raw_parts = [p.strip() for p in pattern.split("%") if p.strip()]
    terms: list[str] = []
    for part in raw_parts:
        for tok in TOKEN_RE.findall(part):
            norm = _norm_text(tok)
            if len(norm) < 2:
                continue
            if norm.isdigit():
                terms.append(f'"{norm}"')
            elif len(norm) >= 4:
                terms.append(f"{norm}*")
            else:
                terms.append(norm)
    dedup = list(dict.fromkeys(terms))[:6]
    return " AND ".join(dedup)


def _run_fts_rows(
    db: sqlite3.Connection,
    fts_expr: str,
    *,
    fetch_limit: int,
    municipality: str | None = "Bauru",
    edition: int | None = None,
    year: str | None = None,
) -> list[sqlite3.Row]:
    if not fts_expr:
        return []
    try:
        if edition is None and year is None:
            # FTS5 ranqueia e corta top-N ANTES de tocar a tabela chunks (~1+ GB em disco).
            where_outer = "WHERE c.municipality = ?" if municipality else ""
            params: list[Any] = [fts_expr, fetch_limit]
            if municipality:
                params.append(municipality)
            sql = f"""
                WITH top_hits AS (
                    SELECT rowid, rank
                    FROM chunks_fts
                    WHERE chunks_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                )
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
                    t.rank AS rank
                FROM top_hits t
                JOIN chunks c ON c.rowid = t.rowid
                JOIN documents d ON d.document_id = c.document_id
                {where_outer}
                ORDER BY t.rank
            """
            return db.execute(sql, params).fetchall()

        clauses = ["chunks_fts MATCH ?"]
        params = [fts_expr]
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
                chunks_fts.rank AS rank
            FROM chunks_fts
            JOIN chunks c ON c.rowid = chunks_fts.rowid
            JOIN documents d ON d.document_id = c.document_id
            WHERE {" AND ".join(clauses)}
            ORDER BY chunks_fts.rank
            LIMIT ?
        """
        params.append(fetch_limit)
        return db.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []


def _append_like_candidates(
    db: sqlite3.Connection,
    results: list[dict[str, Any]],
    *,
    pattern: str,
    municipality: str | None,
    base_score: float,
    row_limit: int = 20,
    edition: int | None = None,
    year: str | None = None,
) -> None:
    fts_expr = _pattern_to_fts(pattern)
    if not fts_expr:
        return
    seen = {item["chunk_id"] for item in results}
    rows = _run_fts_rows(
        db,
        fts_expr,
        fetch_limit=row_limit,
        municipality=municipality,
        edition=edition,
        year=year,
    )
    for row in rows:
        item = dict(row)
        item.pop("rank", None)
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


def _fts_strict_query(question: str) -> str:
    """Consulta FTS5 estrita (AND entre tokens úteis) para interseção rápida."""
    from backend.retrieval.match_policy import (
        CHAT_NOISE,
        GENERIC_LEGAL,
        STOPWORDS,
        legal_stem,
        normalize,
    )

    clauses: list[str] = []
    seen: set[str] = set()
    for token in TOKEN_RE.findall(question):
        cleaned = _sanitize_token(token)
        if len(cleaned) <= 2:
            continue
        norm = normalize(cleaned)
        if norm in STOPWORDS or norm in CHAT_NOISE or norm in seen:
            continue
        seen.add(norm)
        base = f'"{cleaned}"' if " " in cleaned else cleaned
        if norm in GENERIC_LEGAL or legal_stem(norm) != norm:
            stem = legal_stem(norm)
            if len(stem) >= 5:
                clauses.append(f"({base} OR {stem}*)")
                continue
        clauses.append(base)
    if len(clauses) < 2:
        return ""
    return " AND ".join(clauses[:6])


def _append_rows(
    results: list[dict[str, Any]],
    rows: list[sqlite3.Row],
    *,
    fixed_score: float | None = None,
) -> None:
    seen = {item["chunk_id"] for item in results}
    for row in rows:
        item = dict(row)
        rank_val = item.pop("rank", 0.0)
        cid = item["chunk_id"]
        if cid in seen:
            continue
        seen.add(cid)
        item["score"] = fixed_score if fixed_score is not None else -float(rank_val)
        item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
        results.append(item)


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
        broad_query = _fts_query(question)
        if not broad_query:
            return []

        fetch_limit = max(limit * 8, 80)
        results: list[dict[str, Any]] = []

        # 1) Interseção estrita (AND) primeiro: milissegundos mesmo em 1.500+ edições.
        strict_query = _fts_strict_query(question)
        if strict_query:
            strict_rows = _run_fts_rows(
                db,
                strict_query,
                fetch_limit=fetch_limit,
                municipality=municipality,
                edition=edition,
                year=year,
            )
            _append_rows(results, strict_rows)

        # 2) Fallback amplo (OR/NEAR) apenas se a busca estrita retornou poucos itens.
        if len(results) < limit:
            broad_rows = _run_fts_rows(
                db,
                broad_query,
                fetch_limit=fetch_limit,
                municipality=municipality,
                edition=edition,
                year=year,
            )
            _append_rows(results, broad_rows)

        qnorm = _norm_text(question)
        if "conselho" in qnorm and "saude" in qnorm:
            _append_like_candidates(
                db,
                results,
                pattern="%nomeia%conselho%municipal%de%saude%",
                municipality=municipality,
                base_score=45.0,
                edition=edition,
                year=year,
            )
        if "arbovirose" in qnorm or "sala de situação" in qnorm:
            _append_like_candidates(
                db,
                results,
                pattern="%sala de situa%arboviro%",
                municipality=municipality,
                base_score=45.0,
                edition=edition,
                year=year,
            )
        if "negocia" in qnorm and "permanente" in qnorm:
            _append_like_candidates(
                db,
                results,
                pattern="%negoci%permanente%",
                municipality=municipality,
                base_score=45.0,
                edition=edition,
                year=year,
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
                year=year,
            )

        phrase_hints = _phrase_hints(question)
        for phrase in phrase_hints[:3]:
            if len(phrase) < 20:
                continue
            safe_phrase = " ".join(TOKEN_RE.findall(phrase))
            if not safe_phrase:
                continue
            rows = _run_fts_rows(
                db,
                f'"{safe_phrase}"',
                fetch_limit=16,
                municipality=municipality,
                edition=edition,
                year=year,
            )
            _append_rows(results, rows, fixed_score=25.0)

        act_nums = ACT_NUMBER_IN_QUERY.findall(question)
        if act_nums:
            for number in dict.fromkeys(act_nums):
                stem = number.split("/")[0]
                safe_stem = " ".join(TOKEN_RE.findall(stem))
                if not safe_stem:
                    continue
                rows = _run_fts_rows(
                    db,
                    f'"{safe_stem}"',
                    fetch_limit=12,
                    municipality=municipality,
                    edition=edition,
                    year=year,
                )
                _append_rows(results, rows, fixed_score=20.0)

        results = _rerank_results(question, results)
        return results[:limit]
    finally:
        if owns_conn:
            db.close()
