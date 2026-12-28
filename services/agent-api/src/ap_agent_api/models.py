"""SQLAlchemy models for the AP Agent API.

The schema mirrors docs/ARCHITECTURE.md sections 4 and 7. Monetary values are
stored as integer cents and timestamps as UTC. JSON columns hold structured
evidence (validation results, agent trace, review reasons) and keep the schema
compatible between SQLite and PostgreSQL.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


class InvoiceStatus(StrEnum):
    """Lifecycle states of an invoice (docs/ARCHITECTURE.md section 4)."""

    PROCESSING = "PROCESSING"
    AUTO_APPROVED = "AUTO_APPROVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED_PENDING_POSTING = "APPROVED_PENDING_POSTING"
    POSTED = "POSTED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


def _check_constraint_sql(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


class Base(DeclarativeBase):
    """Declarative base for all Agent API tables."""


class Invoice(Base):
    """An invoice received through intake, with extraction, policy and ERP evidence."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            _check_constraint_sql("status", tuple(status.value for status in InvoiceStatus)),
            name="ck_invoices_status",
        ),
        Index("ix_invoices_status", "status"),
        Index("ix_invoices_file_sha256", "file_sha256"),
        Index("ix_invoices_vendor_invoice_number", "vendor_id", "invoice_number"),
    )

    # Identity
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=InvoiceStatus.PROCESSING.value
    )
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="webhook")

    # Document
    original_filename: Mapped[str | None] = mapped_column(String(255))
    document_path: Mapped[str | None] = mapped_column(String(512))
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    document_type: Mapped[str | None] = mapped_column(String(16), default="pdf")

    # Extracted fields
    vendor_name_raw: Mapped[str | None] = mapped_column(String(255))
    vendor_id: Mapped[str | None] = mapped_column(String(64))
    vendor_tax_id: Mapped[str | None] = mapped_column(String(64))
    invoice_number: Mapped[str | None] = mapped_column(String(64))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(3))
    po_number: Mapped[str | None] = mapped_column(String(64))
    line_items: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    subtotal_cents: Mapped[int | None] = mapped_column(BigInteger)
    tax_cents: Mapped[int | None] = mapped_column(BigInteger)
    total_cents: Mapped[int | None] = mapped_column(BigInteger)

    # AI evidence
    extraction_confidence: Mapped[float | None] = mapped_column(Float)
    agent_assessment: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    agent_trace: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    # Deterministic policy output
    validation_results: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    review_reasons: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)

    # Human decision
    reviewer: Mapped[str | None] = mapped_column(String(120))
    review_comment: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    corrections: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    # ERP posting
    erp_bill_id: Mapped[str | None] = mapped_column(String(64))
    erp_posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erp_error: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    # Decision dispatch to n8n
    dispatch_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_dispatch_error: Mapped[str | None] = mapped_column(Text)
    last_dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    audit_events: Mapped[list[AuditEvent]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="AuditEvent.id",
        passive_deletes=True,
    )


class AuditEvent(Base):
    """Append-only audit trail entry attached to an invoice."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False, default="system")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    invoice: Mapped[Invoice] = relationship(back_populates="audit_events")
