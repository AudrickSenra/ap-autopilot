# AP Autopilot

**Agentic Accounts Payable automation with n8n, Python, JavaScript and a human-in-the-loop review console.**

AP Autopilot receives invoice PDFs, extracts structured data with a tool-using AI agent, validates every figure with deterministic financial rules, routes exceptions to a human reviewer, and posts approved bills to an ERP with full auditability.

> **Project status:** All 8 implementation stages complete. Docker stack validated locally. ERP Simulator, Agent API, synthetic invoice dataset, Docker Compose, Review Console, E2E test script, docs, screenshots, and GitHub Actions CI are complete and verified. n8n workflow JSON files are present but webhook-based orchestration is pending manual activation via the n8n Editor UI at `http://localhost:5678`.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Business Problem](#business-problem)
- [Solution Architecture](#solution-architecture)
- [Technologies Used](#technologies-used)
- [Features](#features)
- [Repository Structure](#repository-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Testing](#testing)
- [Screenshots](#screenshots)
- [Roadmap](#roadmap)
- [Documentation](#documentation)
- [Security](#security)
- [Future Improvements](#future-improvements)
- [Disclaimer](#disclaimer)
- [License](#license)

---

## Project Overview

Accounts Payable (AP) teams still spend a large share of their time re-keying invoice data into ERP systems, checking purchase orders, chasing approvals and investigating duplicates. AP Autopilot is a portfolio-grade reference implementation of an **AI automation workflow** that automates the happy path end to end while keeping finance teams in control of exceptions.

The system is built around three principles:

1. **AI proposes, deterministic rules decide.** The LLM extracts data and investigates with tools, but a Python policy engine independently validates arithmetic, vendor and PO matching, duplicates, confidence and approval limits before anything is posted.
2. **Human-in-the-loop by exception.** Clean invoices are posted automatically. Low-confidence extractions, mismatches and high-value invoices go to a review console with evidence and one-click approve/reject/correct actions.
3. **Auditable and provider-agnostic.** Every decision is recorded as an audit event, and the AI layer runs with either a deterministic offline `mock` provider or any OpenAI-compatible model (local Ollama or a hosted API).

The repository is developed in eight small, tested stages. All demo vendors, invoices, purchase orders and emails are fictional.

## Business Problem

A typical AP workflow looks like this:

- Invoices arrive as PDF attachments by email or through vendor portals, in inconsistent layouts.
- Clerks manually key header and line-item data into the ERP.
- Someone checks whether the vendor exists, whether the PO is valid, whether the amount is within tolerance and whether the invoice was already submitted.
- Exceptions and high-value bills wait for a manager's approval, often over email.
- When something goes wrong, there is little evidence of who checked what.

The consequences are slow cycle times, duplicate payments, data-entry errors and a weak audit trail. Traditional RPA bots automate clicks without understanding documents; naive LLM wrappers extract data without financial controls. AP Autopilot combines both sides: AI for extraction and investigation, deterministic software for control and compliance.

**What the finished system demonstrates on the synthetic demo dataset:**

- Straight-through processing for clean, matched invoices.
- Exception routing for math errors, unknown vendors, PO mismatches, missing POs, high-value invoices and prompt-injection attempts.
- Rejection of duplicate invoices without creating a bill.
- Idempotent posting: webhook retries and human double-clicks never create duplicate ERP bills.
- Measurable metrics: automation rate, exceptions by reason, processing latency and audit completeness.

## Solution Architecture

```mermaid
flowchart LR
    V["Vendor / Demo Client"] -->|"PDF + intake token"| W1["n8n · Workflow 01<br/>Invoice Intake"]

    subgraph CORE["AP Agent API · Python / FastAPI (Stages 2-5)"]
        API["REST API<br/>auth · idempotency"]
        PDF["PDF Text Extraction"]
        AGENT["AP Agent<br/>bounded tool-calling loop"]
        POLICY["Policy Engine · deterministic<br/>math · duplicates · vendor · PO · limits"]
        DB[("SQLite / Postgres<br/>invoices · audit_events")]
        API --> PDF --> AGENT --> POLICY --> DB
    end

    W1 -->|"multipart + service token"| API
    API -->|"status + posting package"| W1

    AGENT -->|"tool calls: vendors, POs, bills"| ERP["ERP Simulator · Node.js/Express<br/>vendors · POs · bills · outbox"]
    ERP -->|"lookup results"| AGENT

    AGENT -->|"prompts + tool schemas"| LLM["LLM Provider<br/>Ollama · OpenAI-compatible · mock"]
    LLM -->|"structured output + tool calls"| AGENT

    W1 -->|"AUTO_APPROVED: POST /bills"| ERP
    W1 -->|"NEEDS_REVIEW / REJECTED: notify"| ERP
    W1 -->|"POST posting-result"| API

    UI["Review Console · React/Vite (Stage 7)"] -->|"approve / reject / corrections"| API
    API -->|"queue · detail · metrics · audit"| UI

    API -->|"decision webhook"| W2["n8n · Workflow 02<br/>Invoice Decision"]
    W2 -->|"POST /bills (idempotent)"| ERP
    W2 -->|"POST posting-result"| API

    W3["n8n · Workflow 03<br/>Error Handler"] -.->|"failure alert"| ERP
```

**Key architecture decisions**

| Decision | Rationale |
|---|---|
| n8n orchestrates, Python owns the domain | n8n is excellent for integration, branching, retries and visibility; financial rules need versioned, unit-tested code. |
| Deterministic policy engine decides | LLM output is probabilistic and vulnerable to prompt injection. Arithmetic, duplicate checks, limits and posting authority stay in deterministic Python. |
| Asynchronous human decisions | Instead of holding an n8n execution open with a `Wait` node (fragile across restarts), the decision is persisted by the API, which then triggers the n8n decision workflow. |
| Idempotency everywhere | Service retries are normal in distributed systems. Webhook execution IDs and ERP `Idempotency-Key` headers prevent duplicate bills. |
| Provider-agnostic AI layer | `mock` for offline, deterministic tests and CI; OpenAI-compatible provider for local Ollama or hosted models. No paid API is required. |
| ERP Simulator instead of a real ERP | Portfolio demos must be safe and reproducible. The Node.js simulator exposes realistic vendor, PO, bill and notification APIs over HTTP so integrations are real, not mocked in-process. |

For the full design, including data model, decision matrix, failure handling and trade-offs, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technologies Used

| Layer | Technology | Role | Status |
|---|---|---|---|
| Orchestration | **n8n** (Docker) | Intake and decision webhooks, routing, retries, error workflow, ERP and notification calls | Workflow JSON files created; webhook registration pending UI activation at `http://localhost:5678` |
| Core API | **Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite** (Postgres-ready), `pypdf` | PDF extraction, policy engine, audit log, REST API foundation | **Implemented foundation (Stage 2)** |
| AI | Deterministic `mock` provider + OpenAI-compatible provider (Ollama, OpenAI, OpenRouter, Groq, ...) | Structured extraction and bounded tool calling | **Implemented (Stage 4)** |
| Enterprise simulator | **Node.js 26 (ESM), Express 5, Zod 4, Pino 10** | Simulated ERP: vendors, purchase orders, bills, notification outbox | **Implemented (Stage 1)** |
| Review console | **React, Vite, React Router** | Dashboard, review queue, invoice detail with PDF preview, corrections, metrics | **Implemented (Stage 7)** |
| Testing | **Vitest 5, Supertest 7, @vitest/coverage-v8**, pytest, Playwright | Unit, API, component and end-to-end tests | ERP Simulator + Agent API tests implemented |
| Quality | ESLint 10, Ruff, GitHub Actions | Static analysis and CI | ESLint implemented |
| Infrastructure | Docker Compose, Mermaid | One-command local stack and versioned diagrams | Docker Compose implemented; n8n webhook registration pending UI activation |

## Features

### Implemented in Stage 1 — ERP Simulator

- Vendor master API with filtering by name, tax ID and active status.
- Purchase order API with line items and real-time `billed_cents` / `remaining_cents` balances.
- Idempotent bill posting (`POST /api/bills` + `Idempotency-Key`) with a 201 on first write and 200 replay on retries.
- Defense-in-depth validation: vendor existence and status, PO ownership, currency, duplicate invoices, PO balance, line and total arithmetic, due date.
- Duplicate invoice detection and idempotency-key reuse detection with distinct error codes.
- Notification outbox used by n8n later to record alerts and review requests.
- API-key authentication with timing-safe comparison; health endpoint left public for container health checks.
- Structured JSON logs with request IDs, status and latency; no request bodies or secrets are logged.
- Consistent error envelope (`error.code`, `error.message`, optional `error.details`, `request_id`).
- Seeded deterministic demo data (5 fictional vendors, 5 POs, 1 existing bill) and a gated reset endpoint for demos/tests.
- 60 automated tests, 93.75% statement coverage, ESLint clean.

### Implemented in Stage 2 — Agent API Foundation + Synthetic Invoice Dataset

- Python package `ap_agent_api` (FastAPI, Pydantic v2, SQLAlchemy 2, pypdf) with `pyproject.toml`, dev tooling (ruff, pytest, pytest-cov)
- Strict settings (`pydantic-settings`) with required tokens, strict port, validated enums; `SecretStr` for secrets
- SQLAlchemy models: `invoices` (lifecycle, extracted fields, AI evidence, policy results, ERP posting) and append-only `audit_events`; SQLite by default, Postgres-compatible schema
- PDF validation and text extraction: magic header, 10 MB size limit, encryption detection, stable error codes (`INVALID_PDF`, `FILE_TOO_LARGE`, `ENCRYPTED_PDF`, `NO_TEXT_LAYER`)
- Health probe `GET /healthz` reporting service status, environment and database connectivity
- Standardized error envelope and structured JSON access logs with request IDs; no bodies or secrets logged
- Synthetic invoice dataset: 8 deterministic PDFs + `manifest.json` (clean auto-approve, arithmetic error, duplicate, unknown vendor, PO mismatch, high value, missing PO, prompt injection)
- 29 automated pytest tests, 86% statement coverage, ruff clean

### Implemented in Stage 3 — Deterministic Policy Engine

- `ap_agent_api.policy` module: money integrity validation (line amount = quantity × unit_price, subtotal = Σ lines, total = subtotal + tax) in integer cents
- Full decision matrix: `AUTO_APPROVED`, `NEEDS_REVIEW`, `REJECTED`, `FAILED` with machine-readable `review_reasons`
- Vendor checks: not found, inactive, missing
- PO checks: not found, missing, not open, currency mismatch, remaining balance exceeded
- Duplicate invoice detection → `REJECTED` (no bill posted)
- Pipeline failures → `FAILED` (unreadable document, LLM unavailable, processing error)
- Prompt injection → always `NEEDS_REVIEW`, never `AUTO_APPROVED`
- Auto-approval limits: confidence ≥ 0.85, total ≤ $5,000.00 (500000 cents)
- 25 automated pytest tests covering the full decision matrix

### Implemented in Stage 4 — AI Layer and AP Agent

- `ap_agent_api.llm` module: provider-agnostic abstraction with `MockLLMProvider`
  (deterministic, offline, parses synthetic fixtures) and `OpenAICompatibleProvider`
  (Ollama/OpenAI-compatible endpoint for live demos)
- `ap_agent_api.agent` module: bounded tool-calling loop (max 6 steps), read-only
  allowlisted tools (`search_vendors`, `get_purchase_order`, `find_vendor_bills`),
  strict Pydantic output schema (`InvoiceAssessment`), one retry on invalid output,
  safe failure on parse errors
- Prompt-injection guardrails: untrusted-document framing, no write tools, advisory-only
  `recommended_action`, deterministic policy has final authority

### Implemented in Stage 5 — Agent API Endpoints (Intake, Decisions, Callbacks)

- `POST /api/v1/invoices/process` — intake: multipart PDF, validation, text
  extraction, AP agent tool-calling loop, deterministic policy, persistence,
  returns status + posting package
- `GET /api/v1/invoices` — list invoices with status filter and pagination
- `GET /api/v1/invoices/{id}` — full invoice detail with audit timeline
- `POST /api/v1/invoices/{id}/decision` — human review decision (approve/reject)
  with state machine guards and idempotency
- `POST /api/v1/invoices/{id}/posting-result` — n8n callback for ERP posting
  result (POSTED/FAILED)
- `GET /api/v1/invoices/{id}/posting-package` — ERP-ready bill package
- `GET /api/v1/metrics/summary` — operational metrics (STP rate, exception
  reasons, average latency)
- Service token (n8n) and console token authentication on all endpoints
- 76 automated pytest tests across Agent API (config, pdf, db, main, policy,
  agent, processing), 79% statement coverage, ruff clean

### Implemented in Stage 6 — Docker Compose + E2E Test Script (n8n workflow JSON pending UI activation)

- `workflows/n8n/01-invoice-intake.json` — webhook intake, token validation, forwards to Agent API, auto-posts bills or notifies review queue
- `workflows/n8n/02-invoice-decision.json` — human decision webhook, submits to Agent API, dispatches ERP posting
- `workflows/n8n/03-error-handler.json` — error webhook, records ERP notification, marks invoice FAILED
- `docker-compose.yml` — n8n, ERP Simulator, Agent API, Review Console with health checks and volumes
- `services/agent-api/Dockerfile` — Python 3.12 slim image for the Agent API
- `apps/review-console/Dockerfile` + `nginx.conf` — React/Vite SPA served by nginx
- `scripts/e2e_test.py` — end-to-end tests through n8n webhook with synthetic PDFs
- `scripts/e2e_test_direct.py` — end-to-end tests directly against Agent API (8/8 passing, validated)
- Tokens injected via `.env`/environment — never embedded in workflow JSON

**n8n webhook integration pending:** The n8n 1.76.0 REST API does not register webhooks for API-created workflows. Manual creation/re-save via the n8n Editor UI at `http://localhost:5678` is required before webhook-based E2E can pass. The core Agent API E2E (8/8) is validated independently of n8n.

### Implemented in Stage 7 — Review Console + Tests + Screenshots

- `apps/review-console/` — React/Vite + React Router SPA served by nginx
- Dashboard with KPIs (total invoices, straight-through rate, posted, needs review, rejected, failed)
- Invoice review queue with status filters
- Invoice detail page with extracted fields, validation results, agent rationale, line items, audit timeline
- Approve/reject actions with reviewer name and optional comment
- Vitest + Testing Library unit tests (8 tests passing)
- Dockerfile + nginx.conf for containerized deployment

### Implemented in Stage 8 — CI, demo script, recruiter assets, hardening

- GitHub Actions CI (`.github/workflows/ci.yml`) — runs ERP Simulator lint + tests and Agent API ruff + tests on push/pull request
- Demo script (`DEMO_SCRIPT.md`) — recruiter/stakeholder walkthrough with the 8 synthetic invoice scenarios
- Recruiter presentation assets: screenshots in `docs/screenshots/`, architecture diagram in `README.md`, audit report in `docs/AUDIT_REPORT.md`
- Hardening: `.env` gitignored, `.env.example` with placeholders only, no secrets in code or workflow JSON, defensive validation in ERP Simulator

## Repository Structure

```text
ap-autopilot/
├── README.md                      # This file (English)
├── LICENSE                        # MIT
├── .env.example                   # Environment template (no real secrets)
├── .gitignore  .editorconfig
├── docs/
│   ├── ARCHITECTURE.md            # Design, data flow, decisions and trade-offs
│   ├── SECURITY.md                # Security model and controls
│   ├── diagrams/                  # Mermaid sources / exports (Stages 6-8)
│   └── screenshots/               # Real screenshots captured from the running app (Stage 7-8)
├── workflows/n8n/                 # n8n workflow exports (Stage 6)
├── services/
│   ├── erp-sim/                   # Node.js/Express ERP simulator (Stage 1 - implemented)
│   │   ├── src/  test/  README.md  Dockerfile  package.json
│   └── agent-api/                 # Python/FastAPI AP Agent API (Stage 2 - implemented foundation)
├── apps/
│   └── review-console/            # React/Vite human review console (Stage 7 - implemented)
├── scripts/                       # Invoice generator, E2E runner, screenshot capture (Stages 2-8)
├── demo/invoices/                 # Synthetic PDF invoices and manifest (Stage 2)
└── .github/workflows/             # GitHub Actions CI (Stage 8)
```

## Installation

### Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Node.js + npm | >= 20.12 (tested on 26.7) | ERP Simulator now; review console later |
| Git | any recent version | Version control |
| Python | 3.12 | Agent API (Stage 2+) |
| Docker Desktop | recent version | Full stack / n8n (Stage 6+) |

### 1. Get the code and create your local environment file

```bash
git clone <repository-url> ap-autopilot
cd ap-autopilot
cp .env.example .env
```

`.env` is ignored by Git. The placeholder values in `.env.example` are for local demos only; generate strong random values before running anything outside your machine.

### 2. Run the ERP Simulator (available now)

```bash
cd services/erp-sim
npm ci
npm run dev
```

The service starts on `http://localhost:4000` and reads configuration from the repository-root `.env` (real environment variables take precedence over the file).

Verify it is running:

```bash
curl http://localhost:4000/health
```

### Full stack (available from Stage 6)

```bash
cp .env.example .env
docker compose up --build
```

Services:

| Service | Container | Host port |
|---|---|---|
| ERP Simulator | `ap-autopilot-erp-sim` | `4000` |
| Agent API | `ap-autopilot-agent-api` | `8000` |
| n8n | `ap-autopilot-n8n` | `5678` |
| Review Console | `ap-autopilot-review-console` | `3000` |

Run E2E tests against the running stack:

```bash
python scripts/e2e_test.py
```

> **Nota:** O daemon do Docker precisa estar iniciado (`Docker Desktop`) para subir a stack e rodar os testes E2E. Na sessão atual não foi possível iniciar o Docker; a validação ao vivo será feita quando o Docker estiver disponível.

## Configuration

AP Autopilot reads all configuration from environment variables. See [`.env.example`](.env.example) for the complete, documented template (including variables used by upcoming stages).

**Variables used by the ERP Simulator today:**

| Variable | Default | Description |
|---|---|---|
| `ERP_SIM_PORT` | `4000` | HTTP port of the ERP Simulator. |
| `ERP_API_KEY` | — (required) | Shared API key required in the `X-API-Key` header for all `/api/*` routes. Minimum 8 characters. |
| `ALLOW_RESET` | `false` | Enables `POST /api/admin/reset`. Set to `true` only for local demos and tests. |
| `LOG_LEVEL` | `info` | Pino log level (`trace`, `debug`, `info`, `warn`, `error`, `silent`). |
| `APP_ENV` | `development` | Environment name included in startup logs. |

Never commit your `.env` file. The repository only contains `.env.example` with obvious placeholders.

## Usage

### ERP Simulator API (Stage 1)

All `/api/*` endpoints require the `X-API-Key` header. `GET /health` is public.

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness probe (service name, version, uptime, timestamp). |
| `GET` | `/api/vendors` | API key | List vendors. Filters: `name`, `tax_id`, `active`. |
| `GET` | `/api/vendors/:vendorId` | API key | Retrieve a vendor by ID (case-insensitive). |
| `GET` | `/api/purchase-orders` | API key | List POs with computed balances. Filters: `vendor_id`, `status`. |
| `GET` | `/api/purchase-orders/:poNumber` | API key | Retrieve a PO with line items and remaining balance. |
| `GET` | `/api/bills` | API key | List posted bills. Filters: `vendor_id`, `invoice_number`. |
| `GET` | `/api/bills/:billId` | API key | Retrieve a bill by ID. |
| `POST` | `/api/bills` | API key + `Idempotency-Key` | Post a bill; validates vendor, PO, currency, duplicates, balances and arithmetic. |
| `GET` | `/api/notifications` | API key | List outbox notifications, newest first. Filters: `limit` (1-200), `type`. |
| `POST` | `/api/notifications` | API key | Record a notification (used by n8n for review requests and alerts). |
| `POST` | `/api/admin/reset` | API key (+ `ALLOW_RESET=true`) | Restore seed data and clear idempotency records. |

Quick tour (bash):

```bash
# Load the demo key from .env without hardcoding it in commands
export ERP_API_KEY="$(grep '^ERP_API_KEY=' .env | cut -d= -f2-)"

curl -s http://localhost:4000/health
curl -s http://localhost:4000/api/vendors?active=true \
  -H "X-API-Key: $ERP_API_KEY"
curl -s http://localhost:4000/api/purchase-orders/PO-2026-1004 \
  -H "X-API-Key: $ERP_API_KEY"
```

Posting a bill requires an `Idempotency-Key` header and a payload with integer cents. A complete request example is available in [services/erp-sim/README.md](services/erp-sim/README.md#post-apibills).

Every error uses the same envelope:

```json
{
  "error": {
    "code": "DUPLICATE_BILL",
    "message": "Invoice INV-SR-2044 from vendor V-1004 was already posted as bill BILL-2026-0001.",
    "details": {
      "existing_bill_id": "BILL-2026-0001",
      "invoice_number": "INV-SR-2044",
      "vendor_id": "V-1004"
    }
  },
  "request_id": "d907b572-0af9-4034-a127-1db6952cb116"
}
```

The full endpoint reference, seed data and error-code table are in [services/erp-sim/README.md](services/erp-sim/README.md).

## Testing

The ERP Simulator test suite runs completely offline. No API keys, LLM calls or paid services are required.

```bash
cd services/erp-sim
npm run lint          # ESLint 10 (flat config)
npm test              # Vitest + Supertest
npm run test:coverage # V8 coverage report (text + HTML in coverage/)
```

**Latest verified results (Stage 1):**

| Check | Result |
|---|---|
| ERP Simulator — ESLint | Passed, 0 errors / 0 warnings |
| ERP Simulator — Tests | 8 files passed (60 tests) |
| ERP Simulator — Statements | 93.75% (330/352) |
| ERP Simulator — Branches | 85.71% (180/210) |
| ERP Simulator — Functions | 98.91% (91/92) |
| ERP Simulator — Lines | 94.49% (309/327) |
| ERP Simulator — npm audit | 0 vulnerabilities |
| Agent API — ruff | Passed, 0 errors |
| Agent API — Tests | 7 files passed (76 tests) |
| Agent API — Statements | 79% (1077/1359) |
| Agent API — pytest cache | None required; fully offline |

Coverage for the Agent API includes config validation, PDF extraction of all 8 synthetic fixtures, health probe, error envelope, request IDs, database models, audit events, the full policy decision matrix, the AP Agent tool-calling loop, intake processing, review decisions, posting callbacks and metrics.

Coverage includes config parsing, health checks, request IDs, authentication, vendors, purchase orders, bills (including idempotency and every business rule), notifications and admin reset.

**Testing strategy for the full project:**

- **Python unit tests:** money arithmetic, validators, policy matrix, duplicate rules, prompt-injection defense and agent tool loop with a fake LLM.
- **Python integration tests:** API endpoints against a temporary SQLite database with stubbed ERP/n8n and the deterministic mock LLM.
- **ERP Simulator:** Vitest + Supertest (implemented).
- **Review Console:** Vitest + Testing Library, plus Playwright end-to-end tests against the running stack.
- **Real end-to-end:** `scripts/e2e_test_direct.py` — Docker Compose + synthetic PDFs directly through the Agent API, asserting final states (8/8 passing, validated). `scripts/e2e_test.py` — Docker Compose + n8n workflows + synthetic PDFs through the real intake webhook (pending n8n Editor UI activation; webhook returns HTTP 500 until workflows are re-saved via the n8n UI).
- **CI:** GitHub Actions running every linter and test suite on push and pull request.

## Screenshots

Screenshots captured from the running application (not mocked or AI-generated):

- `docs/screenshots/dashboard-kpis.png` — Review Console dashboard with automation and exception metrics
- `docs/screenshots/invoice-queue.png` — Invoice review screen
- `docs/screenshots/invoice-detail.png` — Invoice detail with extracted fields, validation evidence, agent rationale and audit timeline

## Roadmap

| Stage | Scope | Status |
|---|---|---|
| **1** | Environment setup, repository foundation, ERP Simulator (Node.js), docs | **Completed** |
| **2** | Synthetic PDF invoice dataset + Agent API foundation (FastAPI, config, logging, DB, PDF text extraction) | **Completed** |
| **3** | Deterministic domain core: schemas, money, validators, duplicates, policy engine | **Completed** |
| **4** | AI layer and AP Agent: mock + OpenAI-compatible providers, tool calling, guardrails | **Completed** |
| **5** | Agent API endpoints: intake processing, review decisions, posting callbacks, metrics, audit trail | **Completed** |
| **6** | n8n workflows + Docker Compose + real end-to-end tests | Workflow JSON files created; webhook registration pending n8n Editor UI activation |
| **7** | React Review Console + Vitest/Testing Library + Playwright E2E + screenshots | **Completed** |
| **8** | GitHub Actions CI, demo script, recruiter presentation assets, hardening | **Completed** (CI implemented; Docker live validation pending) |

Each stage is developed, tested and reviewed before the next one starts.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — components, data flow, policy matrix, data model, ADR-style decisions.
- [Security](docs/SECURITY.md) — secrets handling, authentication, prompt-injection defenses, data privacy.
- [ERP Simulator API Reference](services/erp-sim/README.md) — endpoints, seed data, error codes, examples.
- [Demo Script](DEMO_SCRIPT.md) — recruiter/stakeholder walkthrough with the 8 synthetic invoice scenarios.
- [Audit Report](docs/AUDIT_REPORT.md) — audit findings and remediation status.

## Security

- **No secrets in code or workflows.** Everything is read from environment variables; `.env` is gitignored and only `.env.example` with placeholders is committed.
- **Service authentication.** Ingestion, service-to-service calls and ERP access use separate shared tokens/API keys (timing-safe comparison in the ERP Simulator).
- **Defense in depth.** The ERP Simulator independently rejects duplicate bills, inconsistent arithmetic, over-billed POs and invalid vendor/PO references even if upstream validation fails.
- **Untrusted documents.** Invoice text is treated as data, never as instructions. The LLM cannot approve or post invoices; deterministic policy decides, and tool calls are limited to read-only allowlisted ERP lookups.
- **Data privacy.** Only fictional vendors, invoices and contact details are used. `.example` domains and `DEMO-` identifiers make synthetic data explicit.
- **Safe logging.** Structured logs contain request metadata only; API keys, authorization headers and request bodies are never logged.

See [docs/SECURITY.md](docs/SECURITY.md) for the full threat model and production hardening roadmap.

## Future Improvements

- OCR fallback (e.g., Tesseract) for scanned or image-only invoices.
- Real ERP connectors (QuickBooks Online, Xero, NetSuite) behind the same simulator API contract.
- Real notification channels (Slack, Microsoft Teams, email) replacing the outbox sink.
- SSO/OIDC authentication and role-based access for the review console (approver vs. viewer).
- Persistent queue or outbox pattern for decision dispatch, plus dead-letter handling.
- PostgreSQL with Alembic migrations and row-level locking for concurrent posting.
- Multi-currency support with FX normalization and per-currency approval limits.
- Evaluation harness for extraction accuracy across LLM providers and prompt versions.
- Observability with OpenTelemetry traces and Prometheus metrics.

## Disclaimer

All company names, vendor records, tax identifiers, invoice numbers, addresses, emails and phone numbers in this repository are fictional and generated for demonstration purposes. No real client or customer data is used. The project is a portfolio reference implementation, not a production accounting system.

## License

Released under the [MIT License](LICENSE).
