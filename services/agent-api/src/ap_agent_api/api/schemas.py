"""Pydantic request/response schemas for the Agent API.

All monetary values are integer cents. Error envelopes follow the same shape as
the ERP Simulator: { error: { code, message, details? }, request_id }.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    path: str | None = None
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    error: dict[str, Any]
    request_id: str


# ---------------------------------------------------------------------------
# Invoice processing intake
# ---------------------------------------------------------------------------

class InvoiceProcessResponse(BaseModel):
    id: str
    status: str
    idempotency_key: str
    source: str
    vendor_id: str | None = None
    vendor_name_raw: str | None = None
    invoice_number: str | None = None
    po_number: str | None = None
    total_cents: int | None = None
    currency: str | None = None
    extraction_confidence: float | None = None
    review_reasons: list[dict[str, Any]] = Field(default_factory=list)
    validation_results: list[dict[str, Any]] = Field(default_factory=list)
    agent_assessment: dict[str, Any] | None = None
    agent_trace: dict[str, Any] | None = None
    erp_bill_id: str | None = None
    erp_posted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PostingPackage(BaseModel):
    invoice_id: str
    idempotency_key: str
    vendor_id: str
    vendor_name: str | None
    invoice_number: str
    invoice_date: str | None
    due_date: str | None
    currency: str
    po_number: str
    line_items: list[dict[str, Any]]
    subtotal_cents: int
    tax_cents: int
    total_cents: int
    source_invoice_id: str | None


# ---------------------------------------------------------------------------
# Invoice listing / detail
# ---------------------------------------------------------------------------

class InvoiceListItem(BaseModel):
    id: str
    status: str
    idempotency_key: str
    invoice_number: str | None
    vendor_id: str | None
    vendor_name_raw: str | None
    po_number: str | None
    total_cents: int | None
    currency: str | None
    extraction_confidence: float | None
    erp_bill_id: str | None
    created_at: datetime
    updated_at: datetime


class InvoiceDetail(BaseModel):
    id: str
    status: str
    idempotency_key: str
    source: str
    original_filename: str | None
    document_path: str | None
    file_sha256: str | None
    vendor_id: str | None
    vendor_name_raw: str | None
    vendor_tax_id: str | None
    invoice_number: str | None
    invoice_date: str | None
    due_date: str | None
    currency: str | None
    po_number: str | None
    line_items: list[dict[str, Any]] | None
    subtotal_cents: int | None
    tax_cents: int | None
    total_cents: int | None
    extraction_confidence: float | None
    agent_assessment: dict[str, Any] | None
    agent_trace: dict[str, Any] | None
    validation_results: list[dict[str, Any]] | None
    review_reasons: list[dict[str, Any]] | None
    reviewer: str | None
    review_comment: str | None
    reviewed_at: datetime | None
    corrections: dict[str, Any] | None
    erp_bill_id: str | None
    erp_posted_at: datetime | None
    erp_error: dict[str, Any] | None
    dispatch_attempts: int
    last_dispatch_error: str | None
    last_dispatched_at: datetime | None
    created_at: datetime
    updated_at: datetime
    audit_events: list[dict[str, Any]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Human review decision
# ---------------------------------------------------------------------------

class InvoiceDecisionRequest(BaseModel):
    action: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1, max_length=120)
    comment: str | None = Field(default=None, max_length=2000)
    corrections: dict[str, Any] | None = Field(default=None)


class InvoiceDecisionResponse(BaseModel):
    id: str
    status: str
    reviewer: str | None
    reviewed_at: datetime | None
    review_comment: str | None
    corrections: dict[str, Any] | None
    dispatch_required: bool = False


# ---------------------------------------------------------------------------
# Posting callback (from n8n)
# ---------------------------------------------------------------------------

class PostingResultRequest(BaseModel):
    status: Literal["POSTED", "FAILED"]
    erp_bill_id: str | None = None
    error: dict[str, Any] | None = None


class PostingResultResponse(BaseModel):
    id: str
    status: str
    erp_bill_id: str | None = None


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

class MetricsSummary(BaseModel):
    total_invoices: int
    counts_by_status: dict[str, int]
    straight_through_rate: float
    average_processing_latency_seconds: float | None
    exception_reasons: list[dict[str, Any]] = Field(default_factory=list)
    period_started_at: datetime | None = None


# ---------------------------------------------------------------------------
# Document upload
# ---------------------------------------------------------------------------

class DocumentUploadResponse(BaseModel):
    filename: str
    size_bytes: int
    sha256: str
