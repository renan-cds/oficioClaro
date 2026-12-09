"""Sanitização de document_id e paths sob data/ (anti path-traversal)."""

from __future__ import annotations

import re
from pathlib import Path

# Ex.: dom_20251002_4042 · dom_20261113_especial_33
_DOCUMENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,80}$")


def sanitize_document_id(raw: str | None) -> str | None:
    value = (raw or "").strip()
    if not value or ".." in value or "/" in value or "\\" in value:
        return None
    if value.startswith(".") or value.startswith("-"):
        return None
    if not _DOCUMENT_ID_RE.fullmatch(value):
        return None
    return value


def safe_data_file(base_dir: Path, document_id: str, suffix: str) -> Path | None:
    """
    Resolve base_dir / {document_id}{suffix} e exige que fique sob base_dir.
    Retorna None se o id for inválido ou se o path escapar do diretório.
    """
    doc_id = sanitize_document_id(document_id)
    if not doc_id:
        return None
    if not suffix.startswith("."):
        suffix = f".{suffix}"
    base = base_dir.resolve()
    candidate = (base_dir / f"{doc_id}{suffix}").resolve()
    try:
        if not candidate.is_relative_to(base):
            return None
    except AttributeError:
        # Python < 3.9 fallback (não esperado no runtime atual).
        if not str(candidate).startswith(str(base) + "/"):
            return None
    return candidate
