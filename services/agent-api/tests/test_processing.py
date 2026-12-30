"""Integration tests for the Agent API endpoints (Stage 5).

Tests run fully offline using FastAPI's TestClient with mocked ERP client
and agent, and a temporary SQLite database.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from ap_agent_api.agent import InvoiceAssessment, PurchaseOrderMatch, VendorMatch
from ap_agent_api.config import Settings
from ap_agent_api.main import create_app
from ap_agent_api.models import InvoiceStatus
from fastapi.testclient import TestClient


def _make_app(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "ap_autopilot.db"
    env = tmp_path / ".env"
    env.write_text(
        "APP_ENV=testing\n"
        "LOG_LEVEL=warning\n"
        "AGENT_API_BASE_URL=http://localhost:8000\n"
        f"DATABASE_URL=sqlite:///{db_path}\n"
        f"DATA_DIR={tmp_path / 'data'}\n"
        "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
        "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
        "LLM_PROVIDER=mock\n"
        "AUTO_APPROVE_THRESHOLD=0.85\n"
        "AUTO_APPROVE_MAX_AMOUNT_CENTS=500000\n"
        "PO_TOLERANCE_PERCENT=2\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env)  # type: ignore[arg-type]
    app = create_app(settings)
    return TestClient(app)


def _mock_agent_for_auto_approve(app: TestClient) -> None:
    """Replace the app's agent with one that returns AUTO_APPROVED."""
    assessment = InvoiceAssessment(
        vendor_name_raw="Northwind Office Supplies LLC",
        vendor_id="V-1001",
        vendor_tax_id="DEMO-TX-1001",
        invoice_number="INV-NW-3101",
        invoice_date="2026-12-01",
        due_date="2026-12-31",
        currency="USD",
        po_number="PO-2026-1001",
        line_items=[
            {
                "description": "Ergonomic office chairs",
                "quantity": 10,
                "unit_price_cents": 18000,
                "amount_cents": 180000,
            },
            {
                "description": "Standing desk converters",
                "quantity": 5,
                "unit_price_cents": 12000,
                "amount_cents": 60000,
            },
        ],
        subtotal_cents=240000,
        tax_cents=24000,
        total_cents=264000,
        extraction_confidence=0.97,
        discrepancies=[],
        rationale="Clean invoice.",
        recommended_action="AUTO_APPROVE",
        vendor_match=VendorMatch(
            vendor_id="V-1001",
            vendor_name="Northwind Office Supplies LLC",
            vendor_tax_id="DEMO-TX-1001",
            match_confidence=1.0,
        ),
        po_match=PurchaseOrderMatch(
            po_number="PO-2026-1001",
            po_authorized_total_cents=264000,
            po_currency="USD",
            po_remaining_cents=264000,
            po_vendor_id="V-1001",
            match_confidence=1.0,
        ),
    )

    mock_result = MagicMock()
    mock_result.assessment = assessment
    mock_result.steps = 2
    mock_result.tool_calls = []
    mock_result.provider = "mock"
    mock_result.truncated = False

    mock_agent = MagicMock()
    mock_agent.run.return_value = mock_result
    app.app.state.agent = mock_agent  # type: ignore[attr-defined]


def _mock_erp_for_duplicate(app: TestClient, bill_id: str = "BILL-2026-0001") -> None:
    """Replace the app's ERP client to simulate an existing duplicate bill."""
    mock_erp = MagicMock()
    mock_erp.find_bill.return_value = [
        {"id": bill_id, "vendor_id": "V-1004", "invoice_number": "INV-SR-2044"}
    ]
    mock_erp.record_notification.return_value = {"id": "NTF-0001"}
    app.app.state.erp_client = mock_erp  # type: ignore[attr-defined]


def _mock_erp_empty(app: TestClient) -> None:
    """Replace the app's ERP client to simulate no existing bills."""
    mock_erp = MagicMock()
    mock_erp.find_bill.return_value = []
    mock_erp.record_notification.return_value = {"id": "NTF-0001"}
    app.app.state.erp_client = mock_erp  # type: ignore[attr-defined]


# ------------------------------------------------------------------ auth

def test_process_requires_service_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    pdf = Path(__file__).resolve().parents[3] / "demo" / "invoices" / "inv-demo-0001-clean-auto-approve.pdf"
    res = client.post(
        "/api/v1/invoices/process",
        files={"file": ("inv.pdf", pdf.read_bytes(), "application/pdf")},
        headers={"Idempotency-Key": "proc-001"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_process_wrong_service_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    pdf = Path(__file__).resolve().parents[3] / "demo" / "invoices" / "inv-demo-0001-clean-auto-approve.pdf"
    res = client.post(
        "/api/v1/invoices/process",
        files={"file": ("inv.pdf", pdf.read_bytes(), "application/pdf")},
        headers={
            "Idempotency-Key": "proc-002",
            "X-Service-Token": "wrong-token",
        },
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


# ------------------------------------------------------------------ intake

def test_process_clean_invoice_auto_approves(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    _mock_agent_for_auto_approve(client)
    _mock_erp_empty(client)

    pdf = Path(__file__).resolve().parents[3] / "demo" / "invoices" / "inv-demo-0001-clean-auto-approve.pdf"
    res = client.post(
        "/api/v1/invoices/process",
        files={"file": ("inv.pdf", pdf.read_bytes(), "application/pdf")},
        headers={
            "Idempotency-Key": "proc-clean-001",
            "X-Service-Token": "dev-only-service-token-change-me",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["request_id"]
    data = body["data"]
    assert data["status"] == InvoiceStatus.AUTO_APPROVED.value
    assert data["vendor_id"] == "V-1001"
    assert data["invoice_number"] == "INV-NW-3101"
    assert data["total_cents"] == 264000
    assert data["posting_package"] is not None
    assert data["posting_package"]["invoice_number"] == "INV-NW-3101"
    assert data["posting_package"]["total_cents"] == 264000


def test_process_duplicate_invoice_rejected(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    _mock_agent_for_auto_approve(client)
    _mock_erp_for_duplicate(client)

    pdf = Path(__file__).resolve().parents[3] / "demo" / "invoices" / "inv-demo-0003-duplicate-invoice.pdf"
    res = client.post(
        "/api/v1/invoices/process",
        files={"file": ("inv.pdf", pdf.read_bytes(), "application/pdf")},
        headers={
            "Idempotency-Key": "proc-dup-001",
            "X-Service-Token": "dev-only-service-token-change-me",
        },
    )
    assert res.status_code == 200
    body = res.json()
    data = body["data"]
    assert data["status"] == InvoiceStatus.REJECTED.value
    assert any(r["code"] == "DUPLICATE_INVOICE" for r in data["review_reasons"])
    assert data["posting_package"] is None


def test_process_missing_idempotency_key(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    pdf = Path(__file__).resolve().parents[3] / "demo" / "invoices" / "inv-demo-0001-clean-auto-approve.pdf"
    res = client.post(
        "/api/v1/invoices/process",
        files={"file": ("inv.pdf", pdf.read_bytes(), "application/pdf")},
        headers={"X-Service-Token": "dev-only-service-token-change-me"},
    )
    assert res.status_code in {400, 422}


# ------------------------------------------------------------------ list / detail

def test_list_invoices_requires_console_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.get("/api/v1/invoices")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_list_invoices_empty(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.get(
        "/api/v1/invoices",
        headers={"X-Console-Token": "dev-only-console-token-change-me"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["data"] == []
    assert body["meta"]["count"] == 0


def test_get_invoice_not_found(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.get(
        "/api/v1/invoices/00000000-0000-0000-0000-000000000000",
        headers={"X-Console-Token": "dev-only-console-token-change-me"},
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "INVOICE_NOT_FOUND"


# ------------------------------------------------------------------ decision

def test_decision_requires_console_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.post(
        "/api/v1/invoices/some-id/decision",
        json={"action": "approve", "reviewer": "ap-team"},
    )
    assert res.status_code == 401


def test_decision_not_found(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.post(
        "/api/v1/invoices/00000000-0000-0000-0000-000000000000/decision",
        json={"action": "approve", "reviewer": "ap-team"},
        headers={"X-Console-Token": "dev-only-console-token-change-me"},
    )
    assert res.status_code == 404


def test_decision_on_non_reviewable_invoice_conflicts(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    # Create an invoice directly in the app's database with POSTED status
    from ap_agent_api.db import init_db
    from ap_agent_api.models import Invoice

    engine = client.app.state.engine  # type: ignore[attr-defined]
    init_db(engine)
    factory = client.app.state.session_factory  # type: ignore[attr-defined]
    with factory() as session:
        inv = Invoice(
            idempotency_key=f"decision-test-{tmp_path.name}",
            status=InvoiceStatus.POSTED.value,
            vendor_id="V-1001",
            invoice_number="INV-TEST-001",
            total_cents=10000,
        )
        session.add(inv)
        session.commit()
        inv_id = inv.id

    res = client.post(
        f"/api/v1/invoices/{inv_id}/decision",
        json={"action": "approve", "reviewer": "ap-team"},
        headers={"X-Console-Token": "dev-only-console-token-change-me"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "INVOICE_NOT_REVIEWABLE"


# ------------------------------------------------------------------ posting-result

def test_posting_result_requires_service_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.post(
        "/api/v1/invoices/some-id/posting-result",
        json={"status": "POSTED", "erp_bill_id": "BILL-2026-0002"},
    )
    assert res.status_code == 401


def test_posting_result_not_found(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.post(
        "/api/v1/invoices/00000000-0000-0000-0000-000000000000/posting-result",
        json={"status": "POSTED", "erp_bill_id": "BILL-2026-0002"},
        headers={"X-Service-Token": "dev-only-service-token-change-me"},
    )
    assert res.status_code == 404


# ------------------------------------------------------------------ posting package

def test_posting_package_requires_service_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.get("/api/v1/invoices/some-id/posting-package")
    assert res.status_code == 401


# ------------------------------------------------------------------ metrics

def test_metrics_requires_console_token(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.get("/api/v1/metrics/summary")
    assert res.status_code == 401


def test_metrics_empty(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    res = client.get(
        "/api/v1/metrics/summary",
        headers={"X-Console-Token": "dev-only-console-token-change-me"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["data"]["total_invoices"] == 0
    assert body["data"]["straight_through_rate"] == 0.0
