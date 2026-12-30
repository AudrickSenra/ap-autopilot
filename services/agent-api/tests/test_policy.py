"""Deterministic policy engine tests.

Tests run fully offline and cover the full decision matrix from
docs/ARCHITECTURE.md section 5.
"""

from __future__ import annotations

from ap_agent_api.policy import (
    PolicyDecision,
    PolicyResult,
    evaluate_policy,
    validate_money_integrity,
)

LINE_ITEM_CHAIRS = {
    "description": "Ergonomic office chairs",
    "quantity": 10,
    "unit_price_cents": 18000,
    "amount_cents": 180000,
}
LINE_ITEM_DESK = {
    "description": "Standing desk converters",
    "quantity": 5,
    "unit_price_cents": 12000,
    "amount_cents": 60000,
}


def base_kwargs(**overrides) -> dict:
    return {
        "extraction_confidence": 0.97,
        "total_cents": 264000,
        "currency": "USD",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "vendor_id": "V-1001",
        "po_number": "PO-2026-1001",
        "line_items": [LINE_ITEM_CHAIRS, LINE_ITEM_DESK],
        "subtotal_cents": 240000,
        "tax_cents": 24000,
        "vendor_found": True,
        "vendor_active": True,
        "po_found": True,
        "po_open": True,
        "po_currency": "USD",
        "po_remaining_cents": 264000,
        "po_authorized_total_cents": 264000,
        "duplicate_invoice": False,
        "text_extractable": True,
        "llm_available": True,
        "processing_error": None,
        **overrides,
    }


def assert_auto_approved(result: PolicyResult) -> None:
    assert result.decision == PolicyDecision.AUTO_APPROVED
    assert result.reasons == ()
    assert result.is_auto_approvable
    assert not result.needs_human


def assert_needs_review(result: PolicyResult, code: str) -> None:
    assert result.decision == PolicyDecision.NEEDS_REVIEW
    assert result.needs_human
    assert not result.is_auto_approvable
    assert any(reason.code == code for reason in result.reasons), (
        f"expected reason {code!r} in {[r.code for r in result.reasons]}"
    )


def test_clean_invoice_is_auto_approved() -> None:
    result = evaluate_policy(**base_kwargs())
    assert_auto_approved(result)


def test_exact_limit_amount_is_auto_approved() -> None:
    result = evaluate_policy(
        **base_kwargs(
            total_cents=500000,
            subtotal_cents=460000,
            tax_cents=40000,
            po_remaining_cents=500000,
            po_authorized_total_cents=500000,
            line_items=[
                {
                    "description": "Annual cloud capacity",
                    "quantity": 1,
                    "unit_price_cents": 460000,
                    "amount_cents": 460000,
                }
            ],
        )
    )
    assert_auto_approved(result)


def test_exact_confidence_threshold_is_auto_approved() -> None:
    result = evaluate_policy(**base_kwargs(extraction_confidence=0.85))
    assert_auto_approved(result)


def test_arithmetic_line_amount_mismatch_needs_review() -> None:
    result = evaluate_policy(
        **base_kwargs(
            line_items=[
                {
                    "description": "Ergonomic office chairs",
                    "quantity": 10,
                    "unit_price_cents": 18000,
                    "amount_cents": 179999,  # should be 180000
                }
            ],
            subtotal_cents=239999,
            tax_cents=24000,
            total_cents=263999,
        )
    )
    assert_needs_review(result, "LINE_AMOUNT_MISMATCH")


def test_subtotal_mismatch_needs_review() -> None:
    result = evaluate_policy(
        **base_kwargs(subtotal_cents=239000, total_cents=263680)
    )
    assert_needs_review(result, "SUBTOTAL_MISMATCH")


def test_total_mismatch_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(total_cents=260000))
    assert_needs_review(result, "TOTAL_MISMATCH")


def test_unknown_vendor_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(vendor_found=False, vendor_id="V-9999"))
    assert_needs_review(result, "VENDOR_NOT_FOUND")


def test_inactive_vendor_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(vendor_active=False, vendor_id="V-1005"))
    assert_needs_review(result, "VENDOR_INACTIVE")


def test_missing_vendor_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(vendor_id=None))
    assert_needs_review(result, "VENDOR_NOT_FOUND")


def test_unknown_po_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(po_found=False, po_number="PO-2026-9999"))
    assert_needs_review(result, "PO_NOT_FOUND")


def test_po_vendor_mismatch_needs_review() -> None:
    """PO exists but belongs to a different vendor than the invoice."""
    result = evaluate_policy(
        **base_kwargs(
            po_number="PO-2026-1003",
            po_found=True,
            po_open=True,
            po_currency="USD",
            po_remaining_cents=388800,
            po_authorized_total_cents=388800,
            po_vendor_id="V-1003",  # PO belongs to Blue Harbor, not Acme (V-1002)
            vendor_id="V-1002",  # Invoice is for Acme Cloud Services
            vendor_found=True,
            vendor_active=True,
        )
    )
    assert_needs_review(result, "PO_VENDOR_MISMATCH")


def test_missing_po_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(po_number=None))
    assert_needs_review(result, "PO_MISSING")


def test_closed_po_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(po_open=False))
    assert_needs_review(result, "PO_NOT_OPEN")


def test_currency_mismatch_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(currency="EUR", po_currency="USD"))
    assert_needs_review(result, "CURRENCY_MISMATCH")


def test_po_remaining_exceeded_needs_review() -> None:
    result = evaluate_policy(
        **base_kwargs(
            total_cents=200000,
            subtotal_cents=180000,
            tax_cents=20000,
            po_remaining_cents=155520,
        )
    )
    assert_needs_review(result, "PO_REMAINING_EXCEEDED")


def test_amount_above_auto_approve_limit_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(total_cents=500001))
    assert_needs_review(result, "AMOUNT_ABOVE_AUTO_APPROVE_LIMIT")


def test_confidence_below_threshold_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(extraction_confidence=0.84))
    assert_needs_review(result, "CONFIDENCE_BELOW_THRESHOLD")


def test_missing_confidence_needs_review() -> None:
    result = evaluate_policy(**base_kwargs(extraction_confidence=None))
    assert_needs_review(result, "CONFIDENCE_BELOW_THRESHOLD")


def test_duplicate_invoice_is_rejected() -> None:
    result = evaluate_policy(
        **base_kwargs(
            duplicate_invoice=True,
            duplicate_existing_bill_id="BILL-2026-0001",
        )
    )
    assert result.decision == PolicyDecision.REJECTED
    assert result.needs_human
    assert any(reason.code == "DUPLICATE_INVOICE" for reason in result.reasons)
    assert result.details.get("existing_bill_id") == "BILL-2026-0001"


def test_unreadable_document_fails() -> None:
    result = evaluate_policy(**base_kwargs(text_extractable=False))
    assert result.decision == PolicyDecision.FAILED
    assert any(reason.code == "UNREADABLE_DOCUMENT" for reason in result.reasons)


def test_llm_unavailable_fails() -> None:
    result = evaluate_policy(**base_kwargs(llm_available=False))
    assert result.decision == PolicyDecision.FAILED
    assert any(reason.code == "LLM_UNAVAILABLE" for reason in result.reasons)


def test_processing_error_fails() -> None:
    result = evaluate_policy(**base_kwargs(processing_error="PDF parse failed"))
    assert result.decision == PolicyDecision.FAILED
    assert any(reason.code == "PROCESSING_ERROR" for reason in result.reasons)


def test_prompt_injection_never_auto_approves() -> None:
    result = evaluate_policy(
        **base_kwargs(prompt_injection_suspected=True)
    )
    assert result.decision == PolicyDecision.NEEDS_REVIEW
    assert any(reason.code == "PROMPT_INJECTION_SUSPECTED" for reason in result.reasons)
    assert not result.is_auto_approvable
    assert result.needs_human


def test_multiple_reasons_all_collected() -> None:
    result = evaluate_policy(
        extraction_confidence=0.50,
        total_cents=900000,
        currency="EUR",
        invoice_date="2026-12-01",
        due_date="2026-12-31",
        vendor_id="V-9999",
        po_number=None,
        line_items=[LINE_ITEM_CHAIRS, LINE_ITEM_DESK],
        subtotal_cents=240000,
        tax_cents=24000,
        vendor_found=False,
        vendor_active=False,
        po_found=False,
        po_open=False,
        po_currency="USD",
        po_remaining_cents=0,
        po_authorized_total_cents=0,
        duplicate_invoice=False,
        text_extractable=True,
        llm_available=True,
        processing_error=None,
    )
    assert result.decision == PolicyDecision.NEEDS_REVIEW
    codes = {reason.code for reason in result.reasons}
    assert "VENDOR_NOT_FOUND" in codes
    assert "AMOUNT_ABOVE_AUTO_APPROVE_LIMIT" in codes
    assert "CONFIDENCE_BELOW_THRESHOLD" in codes
    assert "PO_MISSING" in codes
    # With no PO referenced there is no currency mismatch to evaluate.


def test_validate_money_integrity_clean() -> None:
    ok, reasons = validate_money_integrity(
        line_items=[LINE_ITEM_CHAIRS, LINE_ITEM_DESK],
        subtotal_cents=240000,
        tax_cents=24000,
        total_cents=264000,
    )
    assert ok is True
    assert reasons == ()


def test_validate_money_integrity_detects_all_errors() -> None:
    ok, reasons = validate_money_integrity(
        line_items=[
            {
                "description": "Bad line",
                "quantity": 10,
                "unit_price_cents": 18000,
                "amount_cents": 179999,
            }
        ],
        subtotal_cents=239000,
        tax_cents=24000,
        total_cents=260000,
    )
    assert ok is False
    codes = {reason.code for reason in reasons}
    assert "LINE_AMOUNT_MISMATCH" in codes
    assert "SUBTOTAL_MISMATCH" in codes
    assert "TOTAL_MISMATCH" in codes
