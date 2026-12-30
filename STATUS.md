# AP Autopilot — Project Status

**Repository:** `ap-autopilot`  
**Branch:** `main`  
**Status:** All 8 implementation stages complete. Docker stack validated locally. Ready for GitHub publication (pending user approval).  
**Last updated:** Tue Dec 30 2026

---

## Version Scope — Initial Demonstrable Release

The initial release demonstrates the complete AP automation flow using three containerized services:

| Service | Port | Role in Demo |
|---|---|---|
| ERP Simulator | 4000 | Simulated enterprise ERP: vendors, purchase orders, bills, notifications |
| Agent API | 8000 | Python/FastAPI core: PDF extraction, AI agent, deterministic policy, audit trail |
| Review Console | 3000 | React/Vite SPA: dashboard, invoice queue, invoice detail, approve/reject |

**n8n** (port 5678) is installed and runs, but webhook-based orchestration is **pending** (see Pending section).

**All data is synthetic/fictional** (`.example` domains, `DEMO-` tax IDs, `555-01xx` phones). No real client information.

---

## What Works — Demonstrated Flows

### 1. ERP Simulator (Stage 1)
- Vendor master, purchase orders, bill posting with idempotency
- Defense-in-depth validation: duplicate detection, arithmetic, PO balance, currency
- API-key authentication with timing-safe comparison
- 60 tests passing, 93.75% statement coverage

### 2. Agent API (Stages 2-5)
- PDF intake, text extraction, AP Agent tool-calling loop
- Deterministic policy engine: money integrity, vendor/PO/duplicate checks, approval limits
- Intake processing, review decisions, posting callbacks, metrics
- 77 tests passing, ~79% statement coverage

### 3. Review Console (Stage 7)
- Dashboard with KPIs (total, straight-through rate, posted, needs review, rejected, failed)
- Invoice review queue with status filters
- Invoice detail: extracted fields, validation results, agent rationale, audit timeline
- Approve/reject actions with reviewer name and comment
- 8 unit tests + 4 Playwright E2E tests passing

### 4. Direct E2E (Agent API) — 8 / 8 passed

Executed `scripts/e2e_test_direct.py` against the running Docker stack. All 8 synthetic invoices produce the expected decision:

| Invoice | Scenario | Expected | Actual | Result |
|---|---|---|---|---|
| inv-demo-0001 | Clean auto-approve | AUTO_APPROVED | AUTO_APPROVED | ✅ PASS |
| inv-demo-0002 | Arithmetic error | NEEDS_REVIEW | NEEDS_REVIEW | ✅ PASS |
| inv-demo-0003 | Duplicate invoice | REJECTED | REJECTED | ✅ PASS |
| inv-demo-0004 | Unknown vendor | NEEDS_REVIEW | NEEDS_REVIEW | ✅ PASS |
| inv-demo-0005 | PO mismatch | NEEDS_REVIEW | NEEDS_REVIEW | ✅ PASS |
| inv-demo-0006 | High value (>$5,000) | NEEDS_REVIEW | NEEDS_REVIEW | ✅ PASS |
| inv-demo-0007 | Missing PO | NEEDS_REVIEW | NEEDS_REVIEW | ✅ PASS |
| inv-demo-0008 | Prompt injection | NEEDS_REVIEW | NEEDS_REVIEW | ✅ PASS |

**Bug fix:** PO-Vendor mismatch (inv-demo-0005) was corrected — the policy engine now flags PO/vendor mismatch instead of auto-approving. Regression test added.

---

## Demo Script — Roteiro de Demonstração

### Pré-requisitos
Docker Desktop iniciado. Repositório clonado em `C:\Users\W\portfolio\ap-autopilot`.

### Passo 1 — Iniciar a stack
```bash
cd C:\Users\W\portfolio\ap-autopilot
cp .env.example .env
docker compose up --build
```

Serviços disponíveis:
- ERP Simulator: http://localhost:4000
- Agent API: http://localhost:8000
- Review Console: http://localhost:3000
- n8n: http://localhost:5678 (webhook pendente)

### Passo 2 — Verificar saúde dos serviços
```bash
curl http://localhost:4000/health
curl http://localhost:8000/healthz
```
Ambos retornam `{"status":"ok"}`.

### Passo 3 — Executar E2E direto (8 faturas)
```bash
python scripts/e2e_test_direct.py
```
Resultado esperado: 8 passed, 0 failed. Cada fatura sintética é processada pelo Agent API com a decisão correta.

### Passo 4 — Walkthrough do Review Console
Abrir http://localhost:3000 no navegador:

1. **Dashboard** — KPIs: total invoices, straight-through rate, posted, needs review, rejected, failed. Tabela de exceções por motivo.
2. **Invoice queue** — Filtrar por `NEEDS_REVIEW`. Clicar "Approve" ou "Reject" com nome do revisor e comentário opcional.
3. **Invoice detail** — Campos extraídos (vendor, PO, totais, datas), resultados de validação, rationale do agente, itens da linha, timeline de auditoria.

### Passo 5 — Verificar estado no ERP
```bash
curl -H "X-API-Key: dev-only-erp-api-key-change-me" \
  http://localhost:4000/api/bills
```
Novos boletos devem aparecer além do seeded `BILL-2026-0001`.

### Passo 6 — Encerrar
```bash
docker compose down
```

---

## Test Results

| Suite | Tests | Coverage (statements) | Lint | Tool |
|---|---|---|---|---|
| ERP Simulator | 60 / 60 | 93.75% | Clean (0 errors) | Vitest + Supertest + ESLint |
| Agent API | 77 / 77 | ~79% | Clean (0 errors) | pytest + ruff |
| Review Console | 8 / 8 | — | — | Vitest + Testing Library |
| Review Console E2E | 4 / 4 | — | — | Playwright |
| **Total unit/integration** | **149 / 149** | | | |

---

## Pending — n8n Webhook Integration

**Status:** Not demonstrated. `scripts/e2e_test.py` returns **0 passed, 8 failed** against the running n8n instance at `http://localhost:5678`. Every intake request returns HTTP 500.

**Observation:** The three n8n workflow JSON files exist in `workflows/n8n/` and were created via the n8n REST API with `active=true`. However, webhook invocation fails. The n8n startup logs contain the message `Cannot read properties of undefined (reading 'description')` during workflow activation. The specific root cause has not been isolated — it may be related to how n8n 1.76.0 handles workflows created via API versus the Editor UI.

**Required to complete:** Manual intervention in the n8n Editor UI at `http://localhost:5678` to create or re-save each workflow, then activate via the UI toggle. After that, run `scripts/e2e_test.py` to confirm 8/8 via webhook.

This does **not** block the core Agent API demonstration, which passes 8/8 independently of n8n.

---

## Documentation (English)

- `README.md` — Project overview, architecture, features, installation, testing, screenshots, roadmap
- `docs/ARCHITECTURE.md` — Full architecture, data model, ADRs
- `docs/SECURITY.md` — Security model, secrets, prompt-injection defense
- `docs/AUDIT_REPORT.md` — Audit findings
- `services/erp-sim/README.md` — ERP API reference
- `services/agent-api/README.md` — Agent API reference
- `DEMO_SCRIPT.md` — Recruiter demo walkthrough

---

## Security

- No passwords/tokens/keys in code or workflow JSON
- `.env` is gitignored; only `.env.example` with placeholders is committed
- Environment variables used for all secrets
- Timing-safe comparison for API keys in ERP Simulator
- Read-only allowlisted LLM tools; deterministic policy has final authority

---

## Pending / Limitations (non-n8n)

1. **Git identity:** `user.name`/`user.email` not configured globally; commits use local identity `AP Autopilot <ap-autopilot@example.invalid>`.
2. **GitHub publication:** Not yet published. Remote not configured. Awaiting user approval to add remote and push.

---

## Next Steps (awaiting user approval)

1. Review the demonstrable scope and demo script above.
2. If approved for the n8n integration: open `http://localhost:5678`, re-save/activate the 3 workflows via the n8n Editor UI, then run `scripts/e2e_test.py`.
3. Configure Git identity (user.name, user.email).
4. Add GitHub remote and push repository (only with explicit approval).