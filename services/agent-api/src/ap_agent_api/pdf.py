"""PDF validation and text extraction.

Invoices are untrusted input. Every PDF is size-checked, verified for the PDF
magic header and parsed in memory. Extraction failures carry a stable code so
the pipeline can mark the invoice as FAILED with a precise reason.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass

from pypdf import PdfReader

MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB

EMPTY_FILE = "EMPTY_FILE"
FILE_TOO_LARGE = "FILE_TOO_LARGE"
INVALID_PDF = "INVALID_PDF"
ENCRYPTED_PDF = "ENCRYPTED_PDF"
NO_TEXT_LAYER = "NO_TEXT_LAYER"


class PdfExtractionError(ValueError):
    """Raised when a PDF cannot be validated or read as text."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class PdfDocument:
    """Result of validating and extracting a PDF document."""

    sha256: str
    size_bytes: int
    page_count: int
    text: str

    @property
    def text_length(self) -> int:
        return len(self.text)


def _normalize_text(raw: str) -> str:
    lines = [line.rstrip() for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def validate_pdf_bytes(data: bytes, *, max_bytes: int = MAX_PDF_BYTES) -> None:
    """Validate raw PDF bytes, raising ``PdfExtractionError`` with a stable code."""
    if not data:
        raise PdfExtractionError(EMPTY_FILE, "The uploaded file is empty.")
    if len(data) > max_bytes:
        raise PdfExtractionError(
            FILE_TOO_LARGE,
            f"PDF exceeds the maximum allowed size of {max_bytes} bytes.",
        )
    if not data.startswith(b"%PDF-"):
        raise PdfExtractionError(INVALID_PDF, "The file is not a PDF document (missing %PDF- header).")


def extract_pdf(data: bytes, *, max_bytes: int = MAX_PDF_BYTES) -> PdfDocument:
    """Validate a PDF in memory and extract its text layer.

    Raises ``PdfExtractionError`` with one of the module-level codes:
    ``EMPTY_FILE``, ``FILE_TOO_LARGE``, ``INVALID_PDF``, ``ENCRYPTED_PDF`` or
    ``NO_TEXT_LAYER``.
    """
    validate_pdf_bytes(data, max_bytes=max_bytes)

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
            except Exception:
                decrypted = 0
            if not decrypted:
                raise PdfExtractionError(
                    ENCRYPTED_PDF,
                    "The PDF is password-protected and cannot be read.",
                )
        page_texts = [page.extract_text() or "" for page in reader.pages]
        page_count = len(reader.pages)
    except PdfExtractionError:
        raise
    except Exception as exc:
        raise PdfExtractionError(INVALID_PDF, f"Unable to read PDF document: {exc}") from exc

    text = _normalize_text("\n\n".join(page_texts))
    if not text:
        raise PdfExtractionError(
            NO_TEXT_LAYER,
            "The PDF contains no extractable text (scanned documents require OCR, which is not supported).",
        )

    return PdfDocument(
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        page_count=page_count,
        text=text,
    )
