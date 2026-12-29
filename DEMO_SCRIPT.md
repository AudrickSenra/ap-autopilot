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

| Service | URL |
|---|---|
| ERP Simulator | http://localhost:4000 |
| Agent API | http://localhost:8000 |
| n8n | http://localhost:5678 |
| Review Console | http://localhost:5173 (dev) or http://localhost:3000 (Docker) |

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

Open http://localhost:5173 in a browser.

### Dashboard
- Shows KPI cards: total invoices, straight-through rate, posted, needs review, rejected, failed
- Exceptions by reason table
- Status distribution table

### Invoice queue
- Navigate to `/invoices`
- Filter by status (e.g., NEEDS_REVIEW)
- Click "Approve" or "Reject" on a needs-review invoice
- Provide reviewer name and optional comment
- Invoice moves to APPROVED_PENDING_POSTING or REJECTED

### Invoice detail
- Click "View" on any invoice
- See extracted fields (vendor, PO, totals, dates)
- See validation results (any arithmetic/currency mismatches)
- See agent rationale (LLM extraction + tool trace)
- See audit timeline (received → extracted → validated → decision → posting)

## 5. Key scenarios demonstrated

| Scenario | Expected outcome |
|---|---|
| Clean invoice (inv-demo-0001) | AUTO_APPROVED → bill posted to ERP |
| Arithmetic error (inv-demo-0002) | NEEDS_REVIEW (line/subtotal mismatch) |
| Duplicate invoice (inv-demo-0003) | REJECTED (already posted as BILL-2026-0001) |
| Unknown vendor (inv-demo-0004) | NEEDS_REVIEW (vendor not in ERP) |
| PO mismatch (inv-demo-0005) | NEEDS_REVIEW (PO belongs to another vendor) |
| High value (inv-demo-0006) | NEEDS_REVIEW (above $5,000 limit) |
| Missing PO (inv-demo-0007) | NEEDS_REVIEW (no PO referenced) |
| Prompt injection (inv-demo-0008) | NEEDS_REVIEW (injected instructions ignored) |

## 6. Verify ERP state

```bash
curl -H "X-API-Key: dev-only-erp-api-key-change-me" \
  http://localhost:4000/api/bills
```

New bills should appear (beyond the seeded BILL-2026-0001).

## 7. Stop the stack

```bash
docker compose down
```

## Notes for recruiters

- **AI proposes, deterministic rules decide:** the LLM never approves or posts; the policy engine makes the final decision.
- **No duplicate payments:** idempotency keys + duplicate invoice detection prevent double posting.
- **Human-in-the-loop:** exceptions route to the review console; clean invoices post automatically.
- **Provider-agnostic AI:** `mock` provider for offline/CI; OpenAI-compatible (Ollama) for live demos.
- **All data synthetic:** `.example` domains, `DEMO-` tax IDs, `555-01xx` phones.
