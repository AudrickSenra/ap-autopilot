"""Invoice list and detail endpoints.

List supports filtering by status and pagination. Detail returns the full
invoice including audit timeline, agent trace, and validation results.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Invoice, InvoiceStatus
from .schemas import InvoiceDetail, InvoiceListItem


def list_invoices(
    *,
    session: Session,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[InvoiceListItem]:
    """List invoices ordered by most recent first."""
    query = session.query(Invoice)
    if status is not None:
        try:
            InvoiceStatus(status)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": f"Invalid status: {status}.",
                    "details": [
                        {
                            "path": "status",
                            "code": "invalid",
                            "message": "Must be a valid invoice status.",
                        }
                    ],
                },
            ) from exc
        query = query.filter(Invoice.status == status)

    rows = (
        query.order_by(Invoice.created_at.desc())
        .offset(offset)
        .limit(min(limit, 200))
        .all()
    )
    return [
        InvoiceListItem(
            id=r.id,
            status=r.status,
            idempotency_key=r.idempotency_key,
            invoice_number=r.invoice_number,
            vendor_id=r.vendor_id,
            vendor_name_raw=r.vendor_name_raw,
            po_number=r.po_number,
            total_cents=r.total_cents,
            currency=r.currency,
            extraction_confidence=r.extraction_confidence,
            erp_bill_id=r.erp_bill_id,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        .model_dump(mode="json")
        for r in rows
    ]


def get_invoice(*, session: Session, invoice_id: str) -> InvoiceDetail:
    """Return a single invoice with full detail and audit timeline."""
    invoice = session.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "INVOICE_NOT_FOUND",
                "message": f"Invoice {invoice_id} was not found.",
            },
        )

    return InvoiceDetail(
        id=invoice.id,
        status=invoice.status,
        idempotency_key=invoice.idempotency_key,
        source=invoice.source,
        original_filename=invoice.original_filename,
        document_path=invoice.document_path,
        file_sha256=invoice.file_sha256,
        vendor_id=invoice.vendor_id,
        vendor_name_raw=invoice.vendor_name_raw,
        vendor_tax_id=invoice.vendor_tax_id,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date.isoformat() if invoice.invoice_date else None,
        due_date=invoice.due_date.isoformat() if invoice.due_date else None,
        currency=invoice.currency,
        po_number=invoice.po_number,
        line_items=invoice.line_items,
        subtotal_cents=invoice.subtotal_cents,
        tax_cents=invoice.tax_cents,
        total_cents=invoice.total_cents,
        extraction_confidence=invoice.extraction_confidence,
        agent_assessment=invoice.agent_assessment,
        agent_trace=invoice.agent_trace,
        validation_results=invoice.validation_results,
        review_reasons=invoice.review_reasons,
        reviewer=invoice.reviewer,
        review_comment=invoice.review_comment,
        reviewed_at=invoice.reviewed_at,
        corrections=invoice.corrections,
        erp_bill_id=invoice.erp_bill_id,
        erp_posted_at=invoice.erp_posted_at,
        erp_error=invoice.erp_error,
        dispatch_attempts=invoice.dispatch_attempts,
        last_dispatch_error=invoice.last_dispatch_error,
        last_dispatched_at=invoice.last_dispatched_at,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
        audit_events=[
            {
                "id": e.id,
                "event_type": e.event_type,
                "actor": e.actor,
                "payload": e.payload,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in invoice.audit_events
        ],
    ).model_dump(mode="json")
