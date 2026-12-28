"""Posting-result callback from n8n Workflow 02 (Invoice Decision).

n8n posts the ERP posting result here after posting a bill. The Agent API
updates the invoice status and records an audit event. Idempotent: repeating
the same result is safe.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import AuditEvent, Invoice, InvoiceStatus
from .schemas import PostingResultRequest, PostingResultResponse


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


def record_posting_result(
    *,
    session: Session,
    invoice: Invoice,
    request: PostingResultRequest,
) -> PostingResultResponse:
    """Record the ERP posting result for an invoice.

    Valid transitions:
    * APPROVED_PENDING_POSTING → POSTED (status=POSTED)
    * APPROVED_PENDING_POSTING → FAILED (status=FAILED, erp_error stored)
    * AUTO_APPROVED → POSTED / FAILED (same handling)
    * Already POSTED/FAILED → idempotent, return current state
    """
    now = _utcnow()

    if invoice.status in {InvoiceStatus.POSTED.value, InvoiceStatus.FAILED.value}:
        # Idempotent: same result already recorded
        return PostingResultResponse(
            id=invoice.id,
            status=invoice.status,
            erp_bill_id=invoice.erp_bill_id,
        )

    if invoice.status not in {
        InvoiceStatus.APPROVED_PENDING_POSTING.value,
        InvoiceStatus.AUTO_APPROVED.value,
    }:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "INVOICE_NOT_POSTABLE",
                "message": (
                    f"Invoice {invoice.id} is in status {invoice.status}; "
                    "only APPROVED_PENDING_POSTING or AUTO_APPROVED invoices "
                    "can receive a posting result."
                ),
            },
        )

    if request.status == "POSTED":
        invoice.status = InvoiceStatus.POSTED.value
        invoice.erp_bill_id = request.erp_bill_id
        invoice.erp_posted_at = now
        invoice.erp_error = None
        event_type = "posting_succeeded"
    else:  # FAILED
        invoice.status = InvoiceStatus.FAILED.value
        invoice.erp_error = request.error or {"code": "ERP_POSTING_FAILED"}
        event_type = "posting_failed"

    session.add(invoice)
    _audit(
        session,
        invoice,
        event_type=event_type,
        actor="n8n",
        payload={
            "status": request.status,
            "erp_bill_id": request.erp_bill_id,
            "error": request.error,
            "previous_status": (
                InvoiceStatus.APPROVED_PENDING_POSTING.value
                or InvoiceStatus.AUTO_APPROVED.value
            ),
        },
    )
    session.commit()

    return PostingResultResponse(
        id=invoice.id,
        status=invoice.status,
        erp_bill_id=invoice.erp_bill_id,
    )
