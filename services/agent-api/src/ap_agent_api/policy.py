"""Deterministic policy engine for AP Autopilot.

The LLM proposes; this module decides. Every rule is expressed in integer cents
and evaluated independently of anything the AI agent claims. The result is a
machine-readable decision plus structured review reasons for the human queue.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class PolicyDecision(StrEnum):
    """Lifecycle decisions produced by the policy engine (ARCHITECTURE.md §5)."""

    AUTO_APPROVED = "AUTO_APPROVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class ReviewReason:
    """One machine-readable reason an invoice needs review or was rejected."""

    code: str
    message: str
    field: str | None = None


@dataclass(frozen=True)
class PolicyResult:
    """Outcome of a deterministic policy evaluation."""

    decision: PolicyDecision
    reasons: tuple[ReviewReason, ...]
    details: dict[str, Any]

    @property
    def is_auto_approvable(self) -> bool:
        return self.decision == PolicyDecision.AUTO_APPROVED

    @property
    def needs_human(self) -> bool:
        return self.decision in {PolicyDecision.NEEDS_REVIEW, PolicyDecision.REJECTED}


def _cents(value: Any, field: str) -> int:
    """Coerce a monetary value to integer cents, raising on non-integers."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be an integer number of cents.")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and float(value).is_integer():
        return int(value)
    raise ValueError(f"{field} must be an integer number of cents.")


def validate_money_integrity(
    *,
    line_items: list[dict[str, Any]],
    subtotal_cents: int,
    tax_cents: int,
    total_cents: int,
) -> tuple[bool, tuple[ReviewReason, ...]]:
    """Verify line/subtotal/total arithmetic. Returns (ok, reasons)."""
    reasons: list[ReviewReason] = []
    line_sum_cents = 0
    for index, item in enumerate(line_items or []):
        try:
            quantity = _cents(item.get("quantity"), f"line_items[{index}].quantity")
            unit_price = _cents(
                item.get("unit_price_cents"), f"line_items[{index}].unit_price_cents"
            )
            amount = _cents(item.get("amount_cents"), f"line_items[{index}].amount_cents")
        except ValueError as exc:
            reasons.append(
                ReviewReason(
                    code="LINE_ITEM_INVALID",
                    message=str(exc),
                    field=f"line_items[{index}]",
                )
            )
            continue
        expected_amount = quantity * unit_price
        if amount != expected_amount:
            reasons.append(
                ReviewReason(
                    code="LINE_AMOUNT_MISMATCH",
                    message=(
                        f"line amount {amount} does not equal "
                        f"quantity {quantity} x unit_price {unit_price} = {expected_amount}"
                    ),
                    field=f"line_items[{index}].amount_cents",
                )
            )
        line_sum_cents += amount

    if subtotal_cents != line_sum_cents:
        reasons.append(
            ReviewReason(
                code="SUBTOTAL_MISMATCH",
                message=(
                    f"subtotal {subtotal_cents} does not equal sum of line amounts {line_sum_cents}"
                ),
                field="subtotal_cents",
            )
        )

    expected_total = subtotal_cents + tax_cents
    if total_cents != expected_total:
        reasons.append(
            ReviewReason(
                code="TOTAL_MISMATCH",
                message=(
                    f"total {total_cents} does not equal subtotal {subtotal_cents} + "
                    f"tax {tax_cents} = {expected_total}"
                ),
                field="total_cents",
            )
        )

    return (len(reasons) == 0), tuple(reasons)


def evaluate_policy(
    *,
    # --- extraction evidence ---
    extraction_confidence: float | None,
    total_cents: int,
    currency: str | None,
    invoice_date: str | None,
    due_date: str | None,
    vendor_id: str | None,
    po_number: str | None,
    line_items: list[dict[str, Any]],
    subtotal_cents: int,
    tax_cents: int,
    source_invoice_id: str | None = None,
    # --- ERP lookup results ---
    vendor_found: bool = False,
    vendor_active: bool = False,
    po_found: bool = False,
    po_open: bool = False,
    po_currency: str | None = None,
    po_remaining_cents: int | None = None,
    po_authorized_total_cents: int | None = None,
    duplicate_invoice: bool = False,
    duplicate_existing_bill_id: str | None = None,
    prompt_injection_suspected: bool = False,
    po_vendor_id: str | None = None,
    # --- pipeline health ---
    text_extractable: bool = True,
    llm_available: bool = True,
    processing_error: str | None = None,
    # --- settings ---
    auto_approve_threshold: float = 0.85,
    auto_approve_max_amount_cents: int = 500_000,
    po_tolerance_percent: float = 2.0,
) -> PolicyResult:
    """Evaluate deterministic financial and security controls for one invoice.

    Validation order mirrors the ERP Simulator: hard failures first, then
    review-worthy exceptions, then auto-approval.
    """
    reasons: list[ReviewReason] = []
    details: dict[str, Any] = {}

    # 1. Pipeline health (unrecoverable → FAILED)
    if processing_error:
        reasons.append(ReviewReason("PROCESSING_ERROR", processing_error))
        return PolicyResult(
            PolicyDecision.FAILED,
            tuple(reasons),
            {"stage": "pipeline", "error": processing_error},
        )
    if not text_extractable:
        reasons.append(
            ReviewReason(
                "UNREADABLE_DOCUMENT",
                "The document contains no extractable text (scanned invoices require OCR).",
                field="document",
            )
        )
        return PolicyResult(PolicyDecision.FAILED, tuple(reasons), {"stage": "pipeline"})
    if not llm_available:
        reasons.append(
            ReviewReason(
                "LLM_UNAVAILABLE",
                "The extraction model is unavailable after retries.",
                field="llm",
            )
        )
        return PolicyResult(PolicyDecision.FAILED, tuple(reasons), {"stage": "pipeline"})

    # 2. Duplicate invoice (absolute rejection — no bill may be posted twice)
    if duplicate_invoice:
        reasons.append(
            ReviewReason(
                "DUPLICATE_INVOICE",
                f"Invoice already posted as bill {duplicate_existing_bill_id}."
                if duplicate_existing_bill_id
                else "A bill for this vendor and invoice number already exists.",
                field="invoice_number",
            )
        )
        return PolicyResult(
            PolicyDecision.REJECTED,
            tuple(reasons),
            {"stage": "duplicate", "existing_bill_id": duplicate_existing_bill_id},
        )

    # 3. Money integrity (defense in depth — also re-checked by the ERP)
    money_ok, money_reasons = validate_money_integrity(
        line_items=line_items,
        subtotal_cents=subtotal_cents,
        tax_cents=tax_cents,
        total_cents=total_cents,
    )
    reasons.extend(money_reasons)
    details["money_integrity_ok"] = money_ok

    # 4. Vendor
    if vendor_id is None:
        reasons.append(
            ReviewReason(
                "VENDOR_NOT_FOUND",
                "No vendor could be matched from the invoice text.",
                field="vendor_id",
            )
        )
    elif not vendor_found:
        reasons.append(
            ReviewReason(
                "VENDOR_NOT_FOUND",
                f"Vendor {vendor_id} is not present in the ERP vendor master.",
                field="vendor_id",
            )
        )
    elif not vendor_active:
        reasons.append(
            ReviewReason(
                "VENDOR_INACTIVE",
                f"Vendor {vendor_id} exists but is inactive.",
                field="vendor_id",
            )
        )

    # 5. Purchase order
    if po_number is None:
        reasons.append(
            ReviewReason(
                "PO_MISSING",
                "The invoice does not reference a purchase order.",
                field="po_number",
            )
        )
    elif not po_found:
        reasons.append(
            ReviewReason(
                "PO_NOT_FOUND",
                f"Purchase order {po_number} was not found in the ERP.",
                field="po_number",
            )
        )
    else:
        details["po_number"] = po_number
        details["po_authorized_total_cents"] = po_authorized_total_cents
        details["po_remaining_cents"] = po_remaining_cents
        if not po_open:
            reasons.append(
                ReviewReason(
                    "PO_NOT_OPEN",
                    f"Purchase order {po_number} is not open for billing.",
                    field="po_number",
                )
            )
        if po_currency and currency and po_currency != currency:
            reasons.append(
                ReviewReason(
                    "CURRENCY_MISMATCH",
                    f"Invoice currency {currency} does not match PO currency {po_currency}.",
                    field="currency",
                )
            )
        if po_vendor_id and vendor_id and po_vendor_id != vendor_id:
            reasons.append(
                ReviewReason(
                    "PO_VENDOR_MISMATCH",
                    f"Purchase order {po_number} belongs to vendor {po_vendor_id}, "
                    f"not vendor {vendor_id}.",
                    field="po_number",
                )
            )

    # 6. Prompt injection — never auto-approve on injected instructions
    #    (detected upstream by the agent/scan layer; flagged here for safety)
    if prompt_injection_suspected:
        reasons.append(
            ReviewReason(
                "PROMPT_INJECTION_SUSPECTED",
                "The document contains instructions aimed at the processing agent; "
                "automatic approval is blocked.",
                field=None,
            )
        )

    # 7. Amount and confidence limits for auto-approval
    max_amount_ok = total_cents <= auto_approve_max_amount_cents
    confidence_ok = (
        extraction_confidence is not None
        and extraction_confidence >= auto_approve_threshold
    )
    details["total_cents"] = total_cents
    details["max_amount_cents"] = auto_approve_max_amount_cents
    details["amount_within_limit"] = max_amount_ok
    details["extraction_confidence"] = extraction_confidence
    details["confidence_threshold"] = auto_approve_threshold
    details["confidence_ok"] = confidence_ok

    if not max_amount_ok:
        reasons.append(
            ReviewReason(
                "AMOUNT_ABOVE_AUTO_APPROVE_LIMIT",
                f"Total {total_cents} cents exceeds the auto-approval limit of "
                f"{auto_approve_max_amount_cents} cents.",
                field="total_cents",
            )
        )
    if not confidence_ok:
        reasons.append(
            ReviewReason(
                "CONFIDENCE_BELOW_THRESHOLD",
                f"Extraction confidence {extraction_confidence} is below the "
                f"auto-approval threshold {auto_approve_threshold}.",
                field="extraction_confidence",
            )
        )

    # 8. PO budget vs invoice total
    if po_found and po_open and po_remaining_cents is not None:
        details["budget_check"] = {
            "po_remaining_cents": po_remaining_cents,
            "invoice_total_cents": total_cents,
            "within_remaining": total_cents <= po_remaining_cents,
        }
        if total_cents > po_remaining_cents:
            reasons.append(
                ReviewReason(
                    "PO_REMAINING_EXCEEDED",
                    f"Invoice total {total_cents} exceeds the PO remaining balance "
                    f"{po_remaining_cents}.",
                    field="total_cents",
                )
            )

    # 9. Decision
    if reasons:
        return PolicyResult(
            PolicyDecision.NEEDS_REVIEW,
            tuple(reasons),
            details,
        )

    return PolicyResult(
        PolicyDecision.AUTO_APPROVED,
        (),
        {
            "stage": "policy",
            "total_cents": total_cents,
            "currency": currency,
            "vendor_id": vendor_id,
            "po_number": po_number,
        },
    )
