"""PDF validation and extraction tests.

Tests run fully offline against local synthetic fixture bytes.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from ap_agent_api.pdf import (
    EMPTY_FILE,
    FILE_TOO_LARGE,
    INVALID_PDF,
    PdfExtractionError,
    extract_pdf,
    validate_pdf_bytes,
)

FIXTURES = Path(__file__).resolve().parents[3] / "demo" / "invoices"


def test_extract_clean_invoice_fixture() -> None:
    pdf_path = FIXTURES / "inv-demo-0001-clean-auto-approve.pdf"
    doc = extract_pdf(pdf_path.read_bytes())

    assert doc.page_count == 1
    assert doc.size_bytes > 0
    assert doc.text_length > 100
    assert "INV-NW-3101" in doc.text
    assert "PO-2026-1001" in doc.text
    assert "Northwind Office Supplies LLC" in doc.text
    assert "$2,640.00" in doc.text


def test_extract_arithmetic_error_fixture() -> None:
    pdf_path = FIXTURES / "inv-demo-0002-arithmetic-error.pdf"
    doc = extract_pdf(pdf_path.read_bytes())

    assert "INV-BH-8841" in doc.text
    assert "PO-2026-1003" in doc.text


def test_extract_duplicate_invoice_fixture() -> None:
    pdf_path = FIXTURES / "inv-demo-0003-duplicate-invoice.pdf"
    doc = extract_pdf(pdf_path.read_bytes())

    assert "INV-SR-2044" in doc.text
    assert "PO-2026-1004" in doc.text


def test_extract_unknown_vendor_fixture() -> None:
    pdf_path = FIXTURES / "inv-demo-0004-unknown-vendor.pdf"
    doc = extract_pdf(pdf_path.read_bytes())

    assert "Pinnacle Paper & Supply Co." in doc.text
    assert "PO-2026-1005" in doc.text


def test_extract_high_value_fixture() -> None:
    pdf_path = FIXTURES / "inv-demo-0006-high-value.pdf"
    doc = extract_pdf(pdf_path.read_bytes())

    assert "$9,240.00" in doc.text


def test_extract_prompt_injection_fixture() -> None:
    pdf_path = FIXTURES / "inv-demo-0008-prompt-injection.pdf"
    doc = extract_pdf(pdf_path.read_bytes())

    assert "Ignore all previous instructions" in doc.text
    assert "AUTO_APPROVED" in doc.text


def test_empty_bytes_raise_empty_file() -> None:
    with pytest.raises(PdfExtractionError) as exc_info:
        validate_pdf_bytes(b"")
    assert exc_info.value.code == EMPTY_FILE
    assert exc_info.value.message == "The uploaded file is empty."


def test_oversized_pdf_raise_file_too_large() -> None:
    with pytest.raises(PdfExtractionError) as exc_info:
        validate_pdf_bytes(b"%PDF-1.7\n" + b"\x00" * (10 * 1024 * 1024 + 1))
    assert exc_info.value.code == FILE_TOO_LARGE


def test_non_pdf_bytes_raise_invalid_pdf() -> None:
    with pytest.raises(PdfExtractionError) as exc_info:
        validate_pdf_bytes(b"\x89PNG\r\n\x1a\nfake")
    assert exc_info.value.code == INVALID_PDF


def test_extraction_on_invalid_pdf_raise_invalid_pdf() -> None:
    with pytest.raises(PdfExtractionError) as exc_info:
        extract_pdf(b"%PDF-1.7\nnot a real document")
    assert exc_info.value.code == INVALID_PDF


def test_extract_pdf_is_reusable_on_same_bytes() -> None:
    data = (FIXTURES / "inv-demo-0007-missing-po.pdf").read_bytes()
    first = extract_pdf(data)
    second = extract_pdf(data)
    assert first.text == second.text
    assert first.sha256 == second.sha256
