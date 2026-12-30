# AP Autopilot — Demo Script

> **Language:** English (code/UI/docs). Conversational guidance in Portuguese when presenting to the user.

This script walks a recruiter or stakeholder through a live demo of AP Autopilot.
All data is synthetic/fictional. No real client information is used.

## Prerequisites

- Docker Desktop running
- Repository cloned at `C:\Users\W\portfolio\ap-autopilot`

## 1. Start the full stack

```bash
cd C:\Users\W\portfolio\ap-autopilot
cp .env.example .env
docker compose up --build
```

Services:

| Service | URL | Status |
|---|---|---|
| ERP Simulator | http://localhost:4000 | ✅ Healthy |
| Agent API | http://localhost:8000 | ✅ Healthy |
| n8n | http://localhost:5678 | ✅ Running |
| Review Console | http://localhost:3000 | ✅ Running |

## 2. Verify health

```bash
curl http://localhost:4000/health
curl http://localhost:8000/healthz
```

Both should return `{"status":"ok"}`.

## 3. Run E2E tests through n8n

```bash
python scripts/e2e_test.py
```

Expected: 8 invoices processed, each reaching its expected decision
(AUTO_APPROVED, NEEDS_REVIEW, or REJECTED).

## 4. Review Console walkthrough

Open http://localhost:3000 in a browser.

### Dashboard
- Shows KPI cards: total invoices, straight-through rate, posted, needs review, rejected, failed
- Exceptions by reason table
- Status distribution table

![Dashboard KPIs](docs/screenshots/dashboard-kpis.png)

### Invoice queue
- Navigate to `/invoices`
- Filter by status (e.g., NEEDS_REVIEW)
- Click "Approve" or "Reject" on a needs-review invoice
- Provide reviewer name and optional comment
- Invoice moves to APPROVED_PENDING_POSTING or REJECTED

![Review Queue](docs/screenshots/invoice-queue.png)

### Invoice detail
- Click "View" on any invoice
- See extracted fields (vendor, PO, totals, dates)
- See validation results (any arithmetic/currency mismatches)
- See agent rationale (LLM extraction + tool trace)
- See audit timeline (received → extracted → validated → decision → posting)

![Invoice Detail](docs/screenshots/invoice-detail.png)

## 5. Key scenarios demonstrated

| Scenario | Expected outcome | Verified |
|---|---|---|
| Clean invoice (inv-demo-0001) | AUTO_APPROVED → bill posted to ERP | ✅ Verified |
| Arithmetic error (inv-demo-0002) | NEEDS_REVIEW (line/subtotal mismatch) | ✅ Verified |
| Duplicate invoice (inv-demo-0003) | REJECTED (already posted as BILL-2026-0001) | ✅ Verified |
| Unknown vendor (inv-demo-0004) | NEEDS_REVIEW (vendor not in ERP) | ✅ Verified |
| PO mismatch (inv-demo-0005) | NEEDS_REVIEW (PO belongs to another vendor) | ✅ Verified |
| High value (inv-demo-0006) | NEEDS_REVIEW (above $5,000 limit) | ✅ Verified |
| Missing PO (inv-demo-0007) | NEEDS_REVIEW (no PO referenced) | ✅ Verified |
| Prompt injection (inv-demo-0008) | NEEDS_REVIEW (injected instructions ignored) | ✅ Verified |

## 6. Verify ERP state

```bash
curl -H "X-API-Key: dev-only-erp-api-key-change-me" \
  http://localhost:4000/api/bills
```

New bills should appear (beyond the seeded BILL-2026-0001).

Example output after processing a clean invoice:
```json
{
  "data": [
    {"id": "BILL-2026-0001", ...},
    {"id": "BILL-2026-0002", "vendor_id": "V-1001", "invoice_number": "INV-NW-3101", ...}
  ]
}
```

## 7. Stop the stack

```bash
docker compose down
```

## 8. Test results summary

All tests executed successfully during this demo session:

| Test Suite | Tests | Result |
|---|---|---|
| ERP Simulator (Vitest + Supertest) | 60 | ✅ Passed |
| Agent API (pytest) | 76 | ✅ Passed |
| Review Console (Vitest + Testing Library) | 8 | ✅ Passed |
| Review Console E2E (Playwright) | 4 | ✅ Passed |
| Manual e2e flow (intake → policy → ERP posting) | 3 scenarios | ✅ Passed |

## 9. Notes for recruiters

- **AI proposes, deterministic rules decide:** the LLM never approves or posts; the policy engine makes the final decision.
- **No duplicate payments:** idempotency keys + duplicate invoice detection prevent double posting.
- **Human-in-the-loop:** exceptions route to the review console; clean invoices post automatically.
- **Provider-agnostic AI:** `mock` provider for offline/CI; OpenAI-compatible (Ollama) for live demos.
- **All data synthetic:** `.example` domains, `DEMO-` tax IDs, `555-01xx` phones.
- **Screenshots captured:** `docs/screenshots/` contains real screenshots of the Review Console dashboard, review queue, and invoice detail.

## 10. n8n Workflows

Three n8n workflows are defined in `workflows/n8n/`:

| Workflow | File | Purpose |
|---|---|---|
| Invoice Intake | `01-invoice-intake.json` | Webhook intake, token validation, forwards to Agent API, auto-posts bills or notifies review queue |
| Invoice Decision | `02-invoice-decision.json` | Human decision webhook, submits to Agent API, dispatches ERP posting |
| Error Handler | `03-error-handler.json` | Error webhook, records ERP notification, marks invoice FAILED |

**Importing workflows:** n8n workflows must be imported through the n8n web UI at http://localhost:5678 (login required). After import, enable the workflows to activate the webhooks.

## 7. Stop the stack

```bash
docker compose down
```