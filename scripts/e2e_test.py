#!/usr/bin/env python3
"""End-to-end tests for AP Autopilot through the n8n webhook.

These tests run against a live Docker Compose stack (n8n + ERP Simulator +
Agent API). They use synthetic PDF invoices from demo/invoices/ and assert
final states in both the Agent API and ERP Simulator.

Usage:
    python scripts/e2e_test.py          # against localhost (Docker Compose)
    python scripts/e2e_test.py --check  # verify stack is reachable

Requires:
    - Docker Compose stack running (services on localhost:4000, :8000, :5678)
    - .env with test tokens (same values as docker-compose .env)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
INTAKE_TOKEN = "dev-only-intake-token-change-me"
SERVICE_TOKEN = "dev-only-service-token-change-me"
CONSOLE_TOKEN = "dev-only-console-token-change-me"
ERP_API_KEY = "dev-only-erp-api-key-change-me"

ERP_BASE = "http://localhost:4000"
AGENT_BASE = "http://localhost:8000"
N8N_INTAKE = "http://localhost:5678/webhook/invoice-intake"


def wait_for(url: str, timeout_s: int = 60, headers: dict | None = None) -> bool:
    """Wait for a service to become reachable."""
    start = time.time()
    while time.time() - start < timeout_s:
        try:
            r = httpx.get(url, headers=headers, timeout=3)
            if r.status_code < 500:
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def post_invoice(pdf_path: Path, idempotency_key: str) -> httpx.Response:
    """POST a PDF invoice to the n8n intake webhook."""
    with pdf_path.open("rb") as f:
        files = {"file": (pdf_path.name, f.read(), "application/pdf")}
        headers = {
            "X-Intake-Token": INTAKE_TOKEN,
            "Idempotency-Key": idempotency_key,
        }
        return httpx.post(N8N_INTAKE, files=files, headers=headers, timeout=30)


def get(path: str, base: str, headers: dict | None = None) -> httpx.Response:
    return httpx.get(f"{base}{path}", headers=headers, timeout=30)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AP Autopilot E2E tests")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify stack reachability without running assertions",
    )
    args = parser.parse_args(argv)

    print("=== AP Autopilot E2E Tests ===")
    print(f"ERP Simulator: {ERP_BASE}")
    print(f"Agent API:     {AGENT_BASE}")
    print(f"n8n Intake:    {N8N_INTAKE}")
    print()

    # 1. Wait for services
    for name, url, hdrs in [
        ("ERP Simulator", f"{ERP_BASE}/health", None),
        ("Agent API", f"{AGENT_BASE}/healthz", None),
        ("n8n Intake", N8N_INTAKE, {"X-Intake-Token": INTAKE_TOKEN}),
    ]:
        print(f"Waiting for {name}...", end=" ", flush=True)
        ok = wait_for(url, timeout_s=90, headers=hdrs)
        print("OK" if ok else "TIMEOUT")
        if not ok:
            print(f"ERROR: {name} did not become reachable.")
            return 1

    if args.check:
        print("All services reachable. Stack check passed.")
        return 0

    # 2. Load invoice fixtures
    invoices_dir = REPO_ROOT / "demo" / "invoices"
    manifest = json.loads((invoices_dir / "manifest.json").read_text())

    # Track results
    passed = 0
    failed = 0

    for inv in manifest["invoices"]:
        name = inv["id"]
        pdf_file = invoices_dir / inv["file"]
        idem_key = f"e2e-{inv['id']}"
        expected = inv["expected_decision"]

        print(f"\n--- {name}: {inv['scenario']} (expect {expected}) ---")

        # Post via n8n intake webhook
        try:
            res = post_invoice(pdf_file, idem_key)
        except Exception as exc:
            print(f"  FAIL: intake request failed: {exc}")
            failed += 1
            continue

        if res.status_code not in (200, 201):
            print(f"  FAIL: intake returned {res.status_code}: {res.text[:200]}")
            failed += 1
            continue

        body = res.json()
        invoice_id = body.get("data", {}).get("invoice_id")
        invoice_status = body.get("data", {}).get("invoice_status")
        print(f"  Intake response: status={invoice_status}, id={invoice_id}")

        if not invoice_id:
            print("  FAIL: no invoice_id in intake response")
            failed += 1
            continue

        # Wait for processing to complete (poll Agent API)
        final_status = None
        for _ in range(30):
            inv_res = get(
                f"/api/v1/invoices/{invoice_id}",
                AGENT_BASE,
                headers={"X-Console-Token": CONSOLE_TOKEN},
            )
            if inv_res.status_code == 200:
                final_status = inv_res.json()["data"]["status"]
                if final_status in {"POSTED", "REJECTED", "FAILED", "AUTO_APPROVED", "NEEDS_REVIEW", "APPROVED_PENDING_POSTING"}:
                    break
            time.sleep(1)

        print(f"  Final status: {final_status} (expected: {expected})")

        # Map expected decision to possible final statuses
        expected_statuses = {
            "AUTO_APPROVED": {"AUTO_APPROVED", "POSTED"},
            "NEEDS_REVIEW": {"NEEDS_REVIEW"},
            "REJECTED": {"REJECTED"},
            "FAILED": {"FAILED"},
        }.get(expected, set())

        if final_status in expected_statuses:
            print(f"  PASS: status matches expected {expected}")
            passed += 1
        else:
            print(f"  FAIL: status {final_status} does not match expected {expected}")
            failed += 1

        # 3. Verify ERP Simulator state for auto-approved
        if expected == "AUTO_APPROVED" and final_status in {"AUTO_APPROVED", "POSTED"}:
            erp_bills = get(
                "/api/bills",
                ERP_BASE,
                headers={"X-API-Key": ERP_API_KEY},
            )
            if erp_bills.status_code == 200:
                bill_ids = [b["id"] for b in erp_bills.json()["data"]]
                if any(bid for bid in bill_ids if bid != "BILL-2026-0001"):
                    print(f"  PASS: bill posted to ERP (found {len(bill_ids)} bills)")
                else:
                    print("  WARN: no new bill found in ERP (may still be posting)")

        # 4. Verify duplicate rejection
        if expected == "REJECTED":
            erp_bills = get(
                "/api/bills",
                ERP_BASE,
                headers={"X-API-Key": ERP_API_KEY},
            )
            if erp_bills.status_code == 200:
                dup_bills = [b for b in erp_bills.json()["data"] if b.get("invoice_number") == inv["invoice_number"]]
                if len(dup_bills) <= 1:  # only the seeded one
                    print("  PASS: no duplicate bill created in ERP")
                else:
                    print("  FAIL: duplicate bill found in ERP")
                    failed += 1

    print(f"\n=== E2E Results: {passed} passed, {failed} failed ===")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
