"""Normalização conservadora de texto oficial."""

from __future__ import annotations

import re

MULTI_SPACE = re.compile(r"[ \t]+")
MULTI_NEWLINE = re.compile(r"\n{3,}")
HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")


def normalize_text(text: str, *, fix_hyphenation: bool = True) -> str:
    """
    Limpa o texto sem reescrever o conteúdo oficial.

    Preserva acentos, números, siglas, pontuação jurídica e o original
    em pipeline separado para auditoria.
    """
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    if fix_hyphenation:
        cleaned = HYPHEN_BREAK.sub(r"\1\2", cleaned)
    cleaned = MULTI_SPACE.sub(" ", cleaned)
    cleaned = MULTI_NEWLINE.sub("\n\n", cleaned)
    return cleaned.strip()


def normalize_document_pages(document: dict) -> dict:
    """Retorna cópia do documento com texto de páginas normalizado."""
    pages = []
    for page in document["pages"]:
        original = page["text"]
        pages.append(
            {
                **page,
                "text_original": original,
                "text": normalize_text(original),
                "char_count": len(normalize_text(original)),
            }
        )
    return {**document, "pages": pages}
