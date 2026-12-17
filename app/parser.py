"""Extract raw text from uploaded PDF, text, or image bytes."""

from __future__ import annotations

import io
from pathlib import Path
from pypdf import PdfReader

SUPPORTED_TEXT_EXTS = {".txt", ".md", ".csv", ".json"}
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


class UnsupportedFileError(ValueError):
    """Raised when an uploaded file type cannot be parsed."""


def extract_text_from_bytes(filename: str, content: bytes) -> tuple[str, list[str]]:
    """Return extracted text and any non-fatal warnings for the uploaded file."""
    ext = Path(filename or "").suffix.lower()
    warnings: list[str] = []

    if ext in SUPPORTED_TEXT_EXTS:
        return content.decode("utf-8", errors="replace").strip(), warnings

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        text = "\n\n".join(p for p in pages if p)
        if not text:
            warnings.append("PDF contained no selectable text (scanned PDFs require OCR).")
        return text, warnings

    if ext in SUPPORTED_IMAGE_EXTS:
        try:
            from PIL import Image
            import pytesseract  # type: ignore[import-not-found]
        except ImportError as exc:
            raise UnsupportedFileError(
                "Image OCR requires Pillow and pytesseract with Tesseract installed."
            ) from exc

        img = Image.open(io.BytesIO(content))
        text = pytesseract.image_to_string(img).strip()
        if not text:
            warnings.append("OCR completed but detected no readable text.")
        return text, warnings

    raise UnsupportedFileError(
        f"Unsupported file extension '{ext or 'none'}'. Supported: .pdf, .txt, .md, .png, .jpg."
    )
