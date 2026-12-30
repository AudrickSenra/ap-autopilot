#!/usr/bin/env python3
"""Direct E2E tests against the Agent API (bypassing n8n webhook).
Validates all 8 synthetic invoice scenarios end-to-end.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_BASE = "http://localhost:8000"
ERP_BASE = "http://localhost:4000"
CONSOLE_TOKEN = "dev-only-console-token-change-me"
ERP_API_KEY = "dev-only-erp-api-key-change-me"


def wait_for(url: str, timeout_s: int = 60, headers: dict | None = None) -> bool:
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


def post_invoice_direct(pdf_path: Path, idempotency_key: str) -> httpx.Response:
    """POST a PDF invoice directly to the Agent API /process endpoint."""
    with pdf_path.open("rb") as f:
        files = {"file": (pdf_path.name, f.read(), "application/pdf")}
        headers = {
            "X-Service-Token": "dev-only-service-token-change-me",
            "Idempotency-Key": idempotency_key,
        }
        return httpx.post(f"{AGENT_BASE}/api/v1/invoices/process", files=files, headers=headers, timeout=30)


def get(path: str, base: str, headers: dict | None = None) -> httpx.Response:
    return httpx.get(f"{base}{path}", headers=headers, timeout=30)


def main() -> int:
    print("=== AP Autopilot Direct E2E Tests (Agent API) ===")
    print(f"Agent API: {AGENT_BASE}")
    print(f"ERP Simulator: {ERP_BASE}")
    print()

    # 1. Wait for services
    for name, url, hdrs in [
        ("Agent API", f"{AGENT_BASE}/healthz", None),
        ("ERP Simulator", f"{ERP_BASE}/health", None),
    ]:
        print(f"Waiting for {name}...", end=" ", flush=True)
        ok = wait_for(url, timeout_s=30, headers=hdrs)
        print("OK" if ok else "TIMEOUT")
        if not ok:
            print(f"ERROR: {name} did not become reachable.")
            return 1

    # 2. Load invoice fixtures
    invoices_dir = REPO_ROOT / "demo" / "invoices"
    manifest = json.loads((invoices_dir / "manifest.json").read_text())

    passed = 0
    failed = 0
    results = []

    for inv in manifest["invoices"]:
        name = inv["id"]
        pdf_file = invoices_dir / inv["file"]
        idem_key = f"direct-{inv['id']}-{int(time.time())}"
        expected = inv["expected_decision"]

        print(f"\n--- {name}: {inv['scenario']} (expect {expected}) ---")

        # Post directly to Agent API
        try:
            res = post_invoice_direct(pdf_file, idem_key)
        except Exception as exc:
            print(f"  FAIL: request failed: {exc}")
            failed += 1
            results.append((name, expected, "ERROR", str(exc)))
            continue

        if res.status_code not in (200, 201):
            print(f"  FAIL: intake returned {res.status_code}: {res.text[:200]}")
            failed += 1
            results.append((name, expected, f"HTTP {res.status_code}", res.text[:100]))
            continue

        body = res.json()
        invoice_id = body.get("data", {}).get("id")
        invoice_status = body.get("data", {}).get("status")
        print(f"  Intake response: status={invoice_status}, id={invoice_id}")

        if not invoice_id:
            print("  FAIL: no invoice id in response")
            failed += 1
            results.append((name, expected, "NO_ID", ""))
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
            results.append((name, expected, final_status, "PASS"))
        else:
            print(f"  FAIL: status {final_status} does not match expected {expected}")
            failed += 1
            results.append((name, expected, final_status or "NONE", "FAIL"))

        # 3. Verify ERP Simulator state for auto-approved
        if expected == "AUTO_APPROVED" and final_status in {"AUTO_APPROVED", "POSTED"}:
            erp_bills = get(
                "/api/bills",
                ERP_BASE,
                headers={"X-API-Key": ERP_API_KEY},
            )
            if erp_bills.status_code == 200:
                bill_ids = [b["id"] for b in erp_bills.json()["data"]]
                new_bills = [bid for bid in bill_ids if bid != "BILL-2026-0001"]
                if new_bills:
                    print(f"  PASS: bill posted to ERP (found {len(new_bills)} new bill(s))")
                else:
                    print("  WARN: no new bill found in ERP")

        # 4. Verify duplicate rejection
        if expected == "REJECTED":
            erp_bills = get(
                "/api/bills",
                ERP_BASE,
                headers={"X-API-Key": ERP_API_KEY},
            )
            if erp_bills.status_code == 200:
                dup_bills = [b for b in erp_bills.json()["data"] if b.get("invoice_number") == inv["invoice_number"]]
                if len(dup_bills) <= 1:
                    print("  PASS: no duplicate bill created in ERP")
                else:
                    print("  FAIL: duplicate bill found in ERP")
                    failed += 1

    print(f"\n=== E2E Results: {passed} passed, {failed} failed ===")
    print("\nSummary table:")
    print(f"{'Invoice':<24} {'Expected':<18} {'Actual':<18} {'Result'}")
    print("-" * 78)
    for name, expected, actual, result in results:
        print(f"{name:<24} {expected:<18} {actual:<18} {result}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
