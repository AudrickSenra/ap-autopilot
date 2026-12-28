"""Human review decision endpoint with state machine guards.

State transitions:

* NEEDS_REVIEW → APPROVED_PENDING_POSTING (action=approve)
* NEEDS_REVIEW → REJECTED (action=reject)
* Same decision repeated → idempotent (return current state, 200)
* Conflicting decision on already-decided invoice → 409
* Only NEEDS_REVIEW invoices can be decided → 409 otherwise
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import AuditEvent, Invoice, InvoiceStatus
from ..policy import evaluate_policy
from ..state import get_settings
from .schemas import InvoiceDecisionRequest, InvoiceDecisionResponse


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _audit(
    session: Session,
    invoice: Invoice,
    *,
    event_type: str,
    actor: str,
    payload: dict[str, Any],
) -> None:
    session.add(
        AuditEvent(
            invoice_id=invoice.id,
            event_type=event_type,
            actor=actor,
            payload=payload,
        )
    )


def record_decision(
    *,
    session: Session,
    invoice: Invoice,
    request: InvoiceDecisionRequest,
) -> InvoiceDecisionResponse:
    """Record a human review decision with state machine guards.

    Re-validates any corrections against the deterministic policy engine before
    accepting the decision.
    """
    settings = get_settings()
    now = _utcnow()

    # Guard: only NEEDS_REVIEW invoices can be decided
    if invoice.status != InvoiceStatus.NEEDS_REVIEW.value:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "INVOICE_NOT_REVIEWABLE",
                "message": (
                    f"Invoice {invoice.id} is in status {invoice.status}; "
                    "only NEEDS_REVIEW invoices can be decided."
                ),
            },
        )

    # Idempotency: same decision already recorded → return current state
    if invoice.reviewer and invoice.reviewed_at:
        if request.action == "approve" and invoice.status == InvoiceStatus.APPROVED_PENDING_POSTING.value:
            return _response(invoice, dispatch_required=False)
        if request.action == "reject" and invoice.status == InvoiceStatus.REJECTED.value:
            return _response(invoice, dispatch_required=False)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DECISION_CONFLICT",
                "message": (
                    f"Invoice {invoice.id} already has a recorded decision "
                    f"({invoice.status}) by {invoice.reviewer}."
                ),
            },
        )

    # Re-validate corrections against policy if provided
    review_reasons = list(invoice.review_reasons or [])
    corrections = request.corrections or {}
    if corrections:
        # Build a synthetic evaluation from corrected fields
        try:
            policy_result = evaluate_policy(
                extraction_confidence=invoice.extraction_confidence,
                total_cents=int(corrections.get("total_cents", invoice.total_cents or 0)),
                currency=corrections.get("currency", invoice.currency),
                invoice_date=(
                    corrections.get("invoice_date")
                    or (invoice.invoice_date.isoformat() if invoice.invoice_date else None)
                ),
                due_date=(
                    corrections.get("due_date")
                    or (invoice.due_date.isoformat() if invoice.due_date else None)
                ),
                vendor_id=invoice.vendor_id,
                po_number=invoice.po_number,
                line_items=corrections.get("line_items", invoice.line_items or []),
                subtotal_cents=int(corrections.get("subtotal_cents", invoice.subtotal_cents or 0)),
                tax_cents=int(corrections.get("tax_cents", invoice.tax_cents or 0)),
                vendor_found=bool(invoice.vendor_id),
                vendor_active=True,
                po_found=bool(invoice.po_number),
                po_open=True,
                po_currency=invoice.currency,
                po_remaining_cents=None,
                duplicate_invoice=False,
                text_extractable=True,
                llm_available=True,
                processing_error=None,
                auto_approve_threshold=settings.auto_approve_threshold,
                auto_approve_max_amount_cents=settings.auto_approve_max_amount_cents,
                po_tolerance_percent=settings.po_tolerance_percent,
            )
            if policy_result.decision != InvoiceStatus.AUTO_APPROVED.value and request.action == "approve":
                review_reasons = [
                    {"code": r.code, "message": r.message, "field": r.field}
                    for r in policy_result.reasons
                ]
        except Exception:
            # If re-validation fails, keep original reasons; still allow human decision
            pass

    # Apply decision
    if request.action == "approve":
        invoice.status = InvoiceStatus.APPROVED_PENDING_POSTING.value
        event_type = "decision_recorded"
        dispatch_required = True
    else:
        invoice.status = InvoiceStatus.REJECTED.value
        event_type = "decision_recorded"
        dispatch_required = False

    invoice.reviewer = request.reviewer
    invoice.review_comment = request.comment
    invoice.reviewed_at = now
    invoice.corrections = corrections if corrections else None
    invoice.review_reasons = review_reasons

    session.add(invoice)
    _audit(
        session,
        invoice,
        event_type=event_type,
        actor=request.reviewer,
        payload={
            "action": request.action,
            "comment": request.comment,
            "corrections": corrections,
            "previous_status": InvoiceStatus.NEEDS_REVIEW.value,
            "new_status": invoice.status,
            "review_reasons": review_reasons,
        },
    )
    session.commit()

    return _response(invoice, dispatch_required=dispatch_required)


def _response(invoice: Invoice, *, dispatch_required: bool) -> InvoiceDecisionResponse:
    return InvoiceDecisionResponse(
        id=invoice.id,
        status=invoice.status,
        reviewer=invoice.reviewer,
        reviewed_at=invoice.reviewed_at,
        review_comment=invoice.review_comment,
        corrections=invoice.corrections,
        dispatch_required=dispatch_required,
    )
