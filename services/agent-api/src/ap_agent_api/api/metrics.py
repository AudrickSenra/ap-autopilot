"""Operational metrics summary endpoint.

Computes counts by status, straight-through processing rate, average
processing latency, and exception reason distribution from the invoice table.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import Invoice, InvoiceStatus
from .schemas import MetricsSummary


def metrics_summary(*, session: Session) -> MetricsSummary:
    """Compute metrics across all invoices."""
    rows = session.query(Invoice).all()
    total = len(rows)

    counts_by_status: dict[str, int] = {}
    for status in InvoiceStatus:
        counts_by_status[status.value] = 0
    for row in rows:
        counts_by_status[row.status] = counts_by_status.get(row.status, 0) + 1

    posted = counts_by_status.get(InvoiceStatus.POSTED.value, 0)
    auto_approved = counts_by_status.get(InvoiceStatus.AUTO_APPROVED.value, 0)
    approved_pending = counts_by_status.get(InvoiceStatus.APPROVED_PENDING_POSTING.value, 0)
    stp_denominator = total
    stp_numerator = posted + auto_approved + approved_pending
    straight_through_rate = (
        round(stp_numerator / stp_denominator, 4) if stp_denominator else 0.0
    )

    # Average processing latency: created_at → updated_at for resolved invoices
    resolved = [
        row
        for row in rows
        if row.status
        in {
            InvoiceStatus.POSTED.value,
            InvoiceStatus.REJECTED.value,
            InvoiceStatus.FAILED.value,
        }
        and row.created_at
        and row.updated_at
    ]
    avg_latency_seconds: float | None = None
    if resolved:
        total_seconds = sum(
            (row.updated_at - row.created_at).total_seconds() for row in resolved
        )
        avg_latency_seconds = round(total_seconds / len(resolved), 2)

    # Exception reasons distribution from review_reasons / validation_results
    reason_counts: dict[str, int] = {}
    for row in rows:
        reasons = row.review_reasons or row.validation_results or []
        for reason in reasons:
            if isinstance(reason, dict):
                code = reason.get("code", "unknown")
            else:
                code = getattr(reason, "code", "unknown")
            reason_counts[code] = reason_counts.get(code, 0) + 1
    exception_reasons = [
        {"code": code, "count": count}
        for code, count in sorted(reason_counts.items(), key=lambda x: -x[1])
    ]

    period_started_at = (
        min((row.created_at for row in rows if row.created_at), default=None)
    )

    return MetricsSummary(
        total_invoices=total,
        counts_by_status=counts_by_status,
        straight_through_rate=straight_through_rate,
        average_processing_latency_seconds=avg_latency_seconds,
        exception_reasons=exception_reasons,
        period_started_at=period_started_at,
    ).model_dump(mode="json")
