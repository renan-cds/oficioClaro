"""Excerpt centrado na query deve validar contra o chunk (reticências / acentos)."""

from __future__ import annotations

from backend.generation.response_validator import _excerpt_matches_chunk
from backend.retrieval.match_policy import excerpt_from_text


def test_excerpt_with_ellipsis_matches_chunk() -> None:
    chunk = (
        "DIÁRIO OFICIAL " + ("lorem " * 80)
        + "Fica exonerada a servidora ANA BEATRIZ CORPASSI do cargo de Analista."
        + (" ipsum" * 80)
    )
    excerpt = excerpt_from_text(chunk, "exoneração ana beatriz corpassi", limit=120)
    assert "…" in excerpt
    assert "CORPASSI" in excerpt or "corpassi" in excerpt.lower()
    assert _excerpt_matches_chunk(excerpt, chunk)


def test_excerpt_centers_without_midword_cut_on_accents() -> None:
    # Query normaliza "exoneração"→"exoneracao"; offset errado cortava "…ONERA".
    body = ("pad " * 60) + "EXONERAÇÃO da servidora ANA BEATRIZ CORPASSI." + (" pad" * 60)
    excerpt = excerpt_from_text(body, "exoneração ana beatriz corpassi", limit=100)
    core = excerpt.strip("…").strip()
    assert "ONERA" not in core or core.upper().startswith("EXONERA")
    assert "EXONERA" in core.upper() or "CORPASSI" in core.upper()
    assert _excerpt_matches_chunk(excerpt, body)
