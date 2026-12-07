"""Validação obrigatória de evidências antes de aceitar a resposta."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.indexing.database import connect, db_path

WHITESPACE_RE = re.compile(r"\s+")


class ValidationError(ValueError):
    pass


def _norm(text: str) -> str:
    return WHITESPACE_RE.sub(" ", (text or "")).strip()


def _get_document(conn: sqlite3.Connection, document_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM documents WHERE document_id = ?",
        (document_id,),
    ).fetchone()


def _get_chunk(conn: sqlite3.Connection, chunk_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM chunks WHERE chunk_id = ?",
        (chunk_id,),
    ).fetchone()


def _is_portal_mirror_act(act: dict[str, Any]) -> bool:
    if act.get("act_type") == "pmb_hit":
        return True
    chunk_ids = act.get("chunk_ids") or []
    return bool(chunk_ids) and str(chunk_ids[0]).startswith("pmb|")


def act_provenance(act: dict[str, Any]) -> str:
    if act.get("provenance") in ("pmb", "local"):
        return str(act["provenance"])
    if act.get("mirror_source") == "pmb_portal" or _is_portal_mirror_act(act):
        return "pmb"
    return "local"


def validate_portal_act(act: dict[str, Any]) -> dict[str, Any]:
    """Ato vindo do portal PMB ao vivo — sem entrada no SQLite local."""
    url = (act.get("source_url") or "").split("#")[0]
    if not url.startswith("https://www2.bauru.sp.gov.br/"):
        raise ValidationError("source_url PMB inválida")
    excerpt = (act.get("excerpt") or act.get("title") or "").strip()
    if not excerpt:
        raise ValidationError("excerpt obrigatório")
    validated = dict(act)
    validated["source_url"] = act.get("source_url") or url
    validated["mirror_source"] = "pmb_portal"
    validated["provenance"] = "pmb"
    return validated


def validate_act(
    act: dict[str, Any],
    *,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """
    Verifica document_id, URL, edição, página, chunk_id e trecho.

    Rejeita número de ato ausente das evidências/metadados validados.
    """
    if act_provenance(act) == "pmb" or _is_portal_mirror_act(act):
        return validate_portal_act(act)

    owns_conn = conn is None
    db = conn or connect(db_path())
    try:
        document_id = act.get("document_id")
        if not document_id:
            raise ValidationError("document_id ausente")

        document = _get_document(db, document_id)
        if document is None:
            raise ValidationError(f"document_id inexistente: {document_id}")

        doc_edition = document["edition"]
        act_edition = act.get("edition")
        if act_edition is not None and act_edition != doc_edition:
            raise ValidationError(
                f"edição {act_edition} não corresponde ao documento {document_id}"
            )
        act_label = act.get("edition_label")
        doc_label = document["edition_label"]
        if act_label and act_label != doc_label:
            raise ValidationError(
                f"edition_label {act_label} não corresponde ao documento {document_id}"
            )

        page_number = act.get("page_number")
        if not isinstance(page_number, int) or page_number < 1:
            raise ValidationError("page_number inválido")
        if page_number > document["page_count"]:
            raise ValidationError(
                f"página {page_number} fora do intervalo 1..{document['page_count']}"
            )

        source_url = act.get("source_url", "")
        official = document["source_url"]
        if not source_url.startswith(official):
            raise ValidationError("source_url não corresponde à URL oficial registrada")

        chunk_ids = act.get("chunk_ids") or []
        if not chunk_ids:
            raise ValidationError("chunk_ids obrigatório")

        excerpt = act.get("excerpt") or ""
        if not excerpt.strip():
            raise ValidationError("excerpt obrigatório")

        matched_chunk = None
        excerpt_norm = _norm(excerpt)
        for chunk_id in chunk_ids:
            chunk = _get_chunk(db, chunk_id)
            if chunk is None:
                raise ValidationError(f"chunk_id inexistente: {chunk_id}")
            if chunk["document_id"] != document_id:
                raise ValidationError(
                    f"chunk {chunk_id} não pertence ao documento {document_id}"
                )
            if chunk["page_number"] != page_number:
                raise ValidationError(
                    f"chunk {chunk_id} não pertence à página {page_number}"
                )
            chunk_norm = _norm(chunk["text"])
            if (
                excerpt_norm[:80] in chunk_norm
                or chunk_norm[:80] in excerpt_norm
                or excerpt_norm in chunk_norm
                or chunk_norm in excerpt_norm
            ):
                matched_chunk = chunk

        if matched_chunk is None:
            raise ValidationError("trecho citado não corresponde aos chunks informados")

        act_number = act.get("act_number")
        if act_number:
            evidence_text = " ".join(
                (_get_chunk(db, chunk_id) or {"text": ""})["text"]  # type: ignore[index]
                for chunk_id in chunk_ids
            )
            meta_number = matched_chunk["act_number"]
            if act_number not in evidence_text and act_number != meta_number:
                raise ValidationError(
                    f"número do ato {act_number} ausente das evidências validadas"
                )

        validated = dict(act)
        validated["source_url"] = f"{official}#page={page_number}"
        validated["page_count"] = document["page_count"]
        validated["publication_date"] = validated.get("publication_date") or document[
            "publication_date"
        ]
        validated["edition"] = doc_edition
        validated["edition_label"] = doc_label
        return validated
    finally:
        if owns_conn:
            db.close()


def validate_response(
    response: dict[str, Any],
    *,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Valida a resposta completa; remove atos inválidos e ajusta status."""
    owns_conn = conn is None
    db = conn or connect(db_path())
    try:
        status = response.get("status", "error")
        acts_in = response.get("acts") or []
        valid_acts: list[dict[str, Any]] = []
        errors: list[str] = []

        for act in acts_in:
            try:
                valid_acts.append(validate_act(act, conn=db))
            except ValidationError as exc:
                errors.append(str(exc))

        if status in {"found", "ambiguous"} and not valid_acts:
            return {
                "status": "not_found",
                "answer": (
                    "Não foi possível validar evidências suficientes no corpus "
                    "indexado do Diário Oficial do Município de Bauru."
                ),
                "acts": [],
                "confidence": "none",
                "refusal_reason": "validation_failed",
                "scope_note": response.get("scope_note")
                or "DOM Bauru — corpus da etapa 1",
                "clarification_prompt": response.get("clarification_prompt"),
                "validation_errors": errors,
            }

        result = dict(response)
        result["acts"] = valid_acts
        if errors:
            result["validation_errors"] = errors
        if status == "found" and len(valid_acts) > 1:
            result["status"] = "ambiguous"
        return result
    finally:
        if owns_conn:
            db.close()
