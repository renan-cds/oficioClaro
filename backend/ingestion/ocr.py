"""OCR por página com Tesseract (somente quando necessário)."""

from __future__ import annotations

from typing import Any


class OCRUnavailableError(RuntimeError):
    """Tesseract ou dependências Python não estão disponíveis."""


def ocr_page_image(
    image_bytes: bytes,
    *,
    lang: str = "por",
) -> dict[str, Any]:
    """
    Aplica OCR em uma imagem de página.

    Retorna texto e metadados. Nunca tratar OCR como transcrição infalível.
    """
    try:
        import pytesseract
        from PIL import Image
        import io
    except ImportError as exc:
        raise OCRUnavailableError(
            "Instale pytesseract, Pillow e o binário Tesseract com idioma português."
        ) from exc

    image = Image.open(io.BytesIO(image_bytes))
    text = pytesseract.image_to_string(image, lang=lang)
    return {
        "text": text,
        "extraction_method": "ocr",
        "ocr_required": True,
        "ocr_review_needed": True,
        "lang": lang,
    }


def is_ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401

        return True
    except ImportError:
        return False
