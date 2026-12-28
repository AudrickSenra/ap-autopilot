"""Database model and persistence tests.

Tests run offline against a temporary SQLite file.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from ap_agent_api.config import Settings
from ap_agent_api.db import create_engine_from_settings, create_session_factory, init_db
from ap_agent_api.models import AuditEvent, Invoice, InvoiceStatus
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def session_factory(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text(
        "LOG_LEVEL=warning\n"
        "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
        "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
        f"DATABASE_URL=sqlite:///{tmp_path / 'ap_autopilot.db'}\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env)  # type: ignore[arg-type]
    engine = create_engine_from_settings(settings)
    init_db(engine)
    yield create_session_factory(engine)
    engine.dispose()


def test_create_invoice_with_statuses(session_factory) -> None:
    with session_factory() as session:
        invoice = Invoice(
            idempotency_key="intake-test-001",
            original_filename="inv-demo-0001.pdf",
            vendor_id="V-1001",
            invoice_number="INV-NW-3101",
            status=InvoiceStatus.PROCESSING.value,
        )
        session.add(invoice)
        session.flush()

        event = AuditEvent(
            invoice_id=invoice.id,
            event_type="received",
            actor="system",
            payload={"source": "webhook"},
        )
        session.add(event)
        session.commit()

    with session_factory() as session:
        saved = session.get(Invoice, invoice.id)
        assert saved is not None
        assert saved.status == InvoiceStatus.PROCESSING.value
        assert saved.vendor_id == "V-1001"
        assert saved.file_sha256 is None
        assert len(saved.audit_events) == 1
        assert saved.audit_events[0].event_type == "received"
        assert saved.created_at is not None


def test_invoice_idempotency_key_is_unique(session_factory) -> None:
    with session_factory() as session:
        first = Invoice(
            idempotency_key="intake-duplicate-001",
            vendor_id="V-1001",
            invoice_number="INV-NW-3101",
            status=InvoiceStatus.PROCESSING.value,
        )
        session.add(first)
        session.flush()

        second = Invoice(
            idempotency_key="intake-duplicate-001",
            vendor_id="V-1002",
            invoice_number="INV-AC-7701",
            status=InvoiceStatus.PROCESSING.value,
        )
        session.add(second)
        with pytest.raises(IntegrityError):
            session.commit()


def test_status_transitions(session_factory) -> None:
    with session_factory() as session:
        invoice = Invoice(
            idempotency_key="intake-status-001",
            status=InvoiceStatus.PROCESSING.value,
        )
        session.add(invoice)
        session.commit()

        invoice.status = InvoiceStatus.NEEDS_REVIEW.value
        invoice.reviewer = "ap-team"
        session.commit()

    with session_factory() as session:
        saved = session.get(Invoice, invoice.id)
        assert saved.status == InvoiceStatus.NEEDS_REVIEW.value
        assert saved.reviewer == "ap-team"
        assert saved.reviewed_at is None
