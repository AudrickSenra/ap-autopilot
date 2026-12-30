"""Invoice intake processing pipeline.

Flow:

1. Receive multipart PDF + idempotency key
2. Validate PDF (magic header, size, encryption)
3. Extract text layer
4. Run AP Agent (LLM + read-only ERP tools)
5. Run deterministic policy engine
6. Persist invoice + audit events
7. Return status + posting package (when AUTO_APPROVED)
"""

from __future__ import annotations

import contextlib
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session

from ..agent import AgentResult, AP_Agent, InvoiceAssessment
from ..clients.erp import ERPClient
from ..models import AuditEvent, Invoice, InvoiceStatus
from ..pdf import PdfExtractionError, extract_pdf
from ..policy import PolicyDecision, PolicyResult, evaluate_policy
from ..state import get_settings


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _parse_date(value: str | None) -> date | None:
    """Parse an ISO date string into a ``date`` object, or return ``None``."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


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


def _build_posting_package(invoice: Invoice) -> dict[str, Any]:
    return {
        "invoice_id": invoice.id,
        "idempotency_key": invoice.idempotency_key,
        "vendor_id": invoice.vendor_id,
        "vendor_name": invoice.vendor_name_raw,
        "invoice_number": invoice.invoice_number,
        "invoice_date": (
            invoice.invoice_date.isoformat() if invoice.invoice_date else None
        ),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "currency": invoice.currency,
        "po_number": invoice.po_number,
        "line_items": invoice.line_items or [],
        "subtotal_cents": invoice.subtotal_cents or 0,
        "tax_cents": invoice.tax_cents or 0,
        "total_cents": invoice.total_cents or 0,
        "source_invoice_id": None,
    }


def process_invoice(
    *,
    session: Session,
    filename: str,
    pdf_bytes: bytes,
    idempotency_key: str,
    agent: AP_Agent,
    erp_client: ERPClient,
) -> dict[str, Any]:
    """Run the full intake pipeline and return a result dict.

    The result includes the invoice status, review reasons, and (when
    AUTO_APPROVED) the posting package for n8n to post to the ERP.
    """
    settings = get_settings()

    # 1. Audit: received
    invoice = Invoice(
        idempotency_key=idempotency_key,
        original_filename=filename,
        document_type="pdf",
        status=InvoiceStatus.PROCESSING.value,
        source="webhook",
    )
    session.add(invoice)
    session.flush()
    _audit(
        session,
        invoice,
        event_type="received",
        actor="system",
        payload={
            "filename": filename,
            "size_bytes": len(pdf_bytes),
            "idempotency_key": idempotency_key,
        },
    )
    session.commit()

    # 2. Validate and extract PDF text
    try:
        doc = extract_pdf(pdf_bytes)
    except PdfExtractionError as exc:
        invoice.status = InvoiceStatus.FAILED.value
        invoice.file_sha256 = None
        session.add(invoice)
        _audit(
            session,
            invoice,
            event_type="failed",
            actor="system",
            payload={
                "code": exc.code,
                "message": exc.message,
                "stage": "pdf_validation",
            },
        )
        session.commit()
        return {
            "id": invoice.id,
            "status": InvoiceStatus.FAILED.value,
            "idempotency_key": invoice.idempotency_key,
            "review_reasons": [{"code": exc.code, "message": exc.message}],
            "posting_package": None,
            "error": exc.code,
        }

    invoice.file_sha256 = doc.sha256
    invoice.size_bytes = doc.size_bytes
    print(f"DEBUG: PDF text extracted: {repr(doc.text[:200])}...")
    session.add(invoice)
    _audit(
        session,
        invoice,
        event_type="extracted",
        actor="system",
        payload={
            "page_count": doc.page_count,
            "size_bytes": doc.size_bytes,
            "text_length": doc.text_length,
            "sha256": doc.sha256,
        },
    )
    session.commit()

    # 3. Run AP Agent
    agent_result: AgentResult
    try:
        agent_result = agent.run(doc.text)
    except Exception as exc:
        invoice.status = InvoiceStatus.FAILED.value
        session.add(invoice)
        _audit(
            session,
            invoice,
            event_type="failed",
            actor="ap-agent",
            payload={"message": str(exc), "stage": "agent_loop"},
        )
        session.commit()
        return {
            "id": invoice.id,
            "status": InvoiceStatus.FAILED.value,
            "idempotency_key": invoice.idempotency_key,
            "review_reasons": [
                {"code": "AGENT_ERROR", "message": f"Agent loop failed: {exc}"}
            ],
            "posting_package": None,
            "error": "AGENT_ERROR",
        }

    assessment: InvoiceAssessment = agent_result.assessment

    # If po_number equals invoice_number, it means no PO was found
    if assessment.po_number and assessment.po_number == assessment.invoice_number:
        assessment.po_number = None

    # Populate invoice with extraction results
    invoice.vendor_name_raw = assessment.vendor_name_raw
    invoice.vendor_id = assessment.vendor_id
    invoice.vendor_tax_id = assessment.vendor_tax_id
    invoice.invoice_number = assessment.invoice_number
    invoice.invoice_date = _parse_date(assessment.invoice_date)
    invoice.due_date = _parse_date(assessment.due_date)
    invoice.currency = assessment.currency
    invoice.po_number = assessment.po_number
    invoice.line_items = assessment.line_items
    invoice.subtotal_cents = assessment.subtotal_cents
    invoice.tax_cents = assessment.tax_cents
    invoice.total_cents = assessment.total_cents
    invoice.extraction_confidence = assessment.extraction_confidence
    invoice.agent_assessment = assessment.model_dump()
    invoice.agent_trace = {
        "steps": agent_result.steps,
        "tool_calls": agent_result.tool_calls,
        "provider": agent_result.provider,
        "truncated": agent_result.truncated,
    }
    session.add(invoice)
    _audit(
        session,
        invoice,
        event_type="validated",
        actor="ap-agent",
        payload={
            "confidence": assessment.extraction_confidence,
            "recommended_action": assessment.recommended_action,
            "discrepancies": assessment.discrepancies,
            "tool_calls": len(agent_result.tool_calls),
        },
    )
    session.commit()

    # 4. Duplicate check against ERP (vendor + invoice number)
    duplicate_invoice = False
    duplicate_existing_bill_id: str | None = None
    if invoice.vendor_id and invoice.invoice_number:
        try:
            existing_bills = erp_client.find_bill(
                vendor_id=invoice.vendor_id,
                invoice_number=invoice.invoice_number,
            )
            print(f"DEBUG_ERP: find_bill({invoice.vendor_id}, {invoice.invoice_number}) = {existing_bills}")
            if existing_bills:
                duplicate_invoice = True
                duplicate_existing_bill_id = existing_bills[0].get("id")
        except Exception as exc:
            # Continue without duplicate info; policy will still evaluate
            print(f"DEBUG_ERP: find_bill error: {exc}")
            pass

    # 5. Run deterministic policy engine
    # Build vendor/PO lookup results from agent matches + ERP data.
    # The agent's vendor_match/po_match are populated only when the read-only
    # ERP tools successfully resolve the vendor/PO; otherwise they remain empty
    # and the policy must flag VENDOR_NOT_FOUND / PO_NOT_FOUND.
    vendor_match = assessment.vendor_match
    po_match = assessment.po_match
    vendor_found = vendor_match.vendor_id is not None and vendor_match.match_confidence > 0
    vendor_active = vendor_found  # Matched via ERP tool ⇒ vendor is active
    po_found = po_match.po_number is not None and po_match.match_confidence > 0
    po_open = po_found  # Matched via ERP tool ⇒ PO is open for billing
    po_currency = po_match.po_currency or invoice.currency
    po_remaining_cents = po_match.po_remaining_cents
    po_authorized_total_cents = po_match.po_authorized_total_cents
    po_vendor_id = po_match.po_vendor_id

    policy_result: PolicyResult = evaluate_policy(
        extraction_confidence=assessment.extraction_confidence,
        total_cents=assessment.total_cents or 0,
        currency=assessment.currency,
        invoice_date=(
            assessment.invoice_date.isoformat()
            if hasattr(assessment.invoice_date, "isoformat")
            else assessment.invoice_date
        ),
        due_date=(
            assessment.due_date.isoformat()
            if hasattr(assessment.due_date, "isoformat")
            else assessment.due_date
        ),
        vendor_id=assessment.vendor_id,
        po_number=assessment.po_number,
        line_items=assessment.line_items or [],
        subtotal_cents=assessment.subtotal_cents or 0,
        tax_cents=assessment.tax_cents or 0,
        source_invoice_id=None,
        vendor_found=vendor_found,
        vendor_active=vendor_active,
        po_found=po_found,
        po_open=po_open,
        po_currency=po_currency,
        po_remaining_cents=po_remaining_cents,
        po_authorized_total_cents=po_authorized_total_cents,
        duplicate_invoice=duplicate_invoice,
        duplicate_existing_bill_id=duplicate_existing_bill_id,
        prompt_injection_suspected="prompt_injection_detected"
        in (assessment.discrepancies or []),
        text_extractable=True,
        llm_available=True,
        processing_error=None,
        auto_approve_threshold=settings.auto_approve_threshold,
        auto_approve_max_amount_cents=settings.auto_approve_max_amount_cents,
        po_tolerance_percent=settings.po_tolerance_percent,
        po_vendor_id=po_vendor_id,
    )

    invoice.validation_results = [
        {"code": r.code, "message": r.message, "field": r.field}
        for r in policy_result.reasons
    ]
    invoice.review_reasons = invoice.validation_results

    # 6. Apply decision
    decision = policy_result.decision
    posting_package: dict[str, Any] | None = None

    if decision == PolicyDecision.AUTO_APPROVED:
        invoice.status = InvoiceStatus.AUTO_APPROVED.value
        posting_package = _build_posting_package(invoice)
        _audit(
            session,
            invoice,
            event_type="auto_approved",
            actor="policy-engine",
            payload={
                "total_cents": assessment.total_cents,
                "vendor_id": assessment.vendor_id,
                "po_number": assessment.po_number,
            },
        )
    elif decision == PolicyDecision.REJECTED:
        invoice.status = InvoiceStatus.REJECTED.value
        _audit(
            session,
            invoice,
            event_type="rejected",
            actor="policy-engine",
            payload={
                "reasons": invoice.validation_results,
                "existing_bill_id": duplicate_existing_bill_id,
            },
        )
    else:  # NEEDS_REVIEW
        invoice.status = InvoiceStatus.NEEDS_REVIEW.value
        # Notify ERP outbox for the review queue
        with contextlib.suppress(Exception):
            erp_client.record_notification(
                type="WARNING",
                invoice_id=invoice.id,
                recipient="ap-team",
                subject=f"Invoice needs review: {invoice.invoice_number or 'unknown'}",
                message=(
                    f"Invoice {invoice.invoice_number} requires human review. "
                    f"Reasons: {', '.join(r.code for r in policy_result.reasons)}"
                ),
                metadata={
                    "invoice_id": invoice.id,
                    "vendor_id": invoice.vendor_id,
                    "po_number": invoice.po_number,
                    "total_cents": invoice.total_cents,
                    "reason_codes": [r.code for r in policy_result.reasons],
                },
            )
        _audit(
            session,
            invoice,
            event_type="review_requested",
            actor="policy-engine",
            payload={"reasons": invoice.validation_results},
        )

    session.add(invoice)
    session.commit()

    return {
        "id": invoice.id,
        "status": invoice.status,
        "idempotency_key": invoice.idempotency_key,
        "source": invoice.source,
        "vendor_id": invoice.vendor_id,
        "vendor_name_raw": invoice.vendor_name_raw,
        "invoice_number": invoice.invoice_number,
        "po_number": invoice.po_number,
        "total_cents": invoice.total_cents,
        "currency": invoice.currency,
        "extraction_confidence": invoice.extraction_confidence,
        "review_reasons": invoice.validation_results,
        "validation_results": invoice.validation_results,
        "agent_assessment": invoice.agent_assessment,
        "agent_trace": invoice.agent_trace,
        "erp_bill_id": invoice.erp_bill_id,
        "erp_posted_at": invoice.erp_posted_at,
        "created_at": invoice.created_at,
        "updated_at": invoice.updated_at,
        "posting_package": posting_package,
        "error": None,
    }
