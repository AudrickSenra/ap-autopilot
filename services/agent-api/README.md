# AP Agent API

Foundation of the AP Autopilot Accounts Payable agent: deterministic financial controls around a tool-using AI agent that extracts invoice data and posts approved bills to the ERP Simulator.

> **Status:** Stage 2 of 8 complete — service foundation, configuration, database models, PDF validation/extraction, structured logging and health probe. The AI agent, policy engine and processing endpoints are built in Stages 3–5.

- **Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, pypdf, `pydantic-settings`
- **Tests:** pytest (29 tests, fully offline, mock LLM provider)
- **Configuration:** environment variables only; repository-root `.env` is loaded as fallback; `.env` is gitignored
- **Database:** SQLite by default, Postgres-compatible schema; integer cents for all money; append-only `audit_events`

---

## Features (Stage 2)

- Strict settings with startup-fast validation (required tokens ≥ 16 chars, strict port, validated enums)
- Secret values masked via `pydantic_settings.SecretStr`
- Structured JSON logs with request IDs; no bodies or secrets logged
- SQLAlchemy models: `invoices` (lifecycle, extracted fields, AI evidence, policy results, ERP posting) and `audit_events`
- PostgreSQL-compatible schema; SQLite for local demos and tests
- PDF validation: magic header, size limit (10 MB), encryption detection, text-layer extraction with stable error codes (`INVALID_PDF`, `FILE_TOO_LARGE`, `ENCRYPTED_PDF`, `NO_TEXT_LAYER`)
- Health probe: `GET /healthz` reports service status, environment and database connectivity
- Standardized error envelope (`error.code`, `error.message`, optional `error.details`, `request_id`)

---

## Quick Start

From the repository root:

```bash
cp .env.example .env
cd services/agent-api
python -m venv .venv
.\.venv\Scripts\activate        # Windows PowerShell
# or: source .venv/bin/activate  # Linux/macOS
pip install -e ".[dev]"
python -m ap_agent_api
```

The API listens on `http://127.0.0.1:8000` and reads the repository-root `.env` automatically; process environment variables take precedence.

```bash
curl http://127.0.0.1:8000/healthz
```

Expected response:

```json
{
  "status": "ok",
  "service": "ap-agent-api",
  "version": "0.1.0",
  "environment": "development",
  "database": "ok",
  "timestamp": "2026-12-28T20:56:31.11Z"
}
```

Configuration values with relative paths (`DATA_DIR`, `DATABASE_URL`) are resolved against the repository root.

---

## Configuration

| Variable | Required | Default | Description |
|---|---|---|---|
| `APP_ENV` | No | `development` | Environment name, shown in startup and health logs. |
| `LOG_LEVEL` | No | `info` | Log level: `debug`, `info`, `warning`, `error`, `critical`. |
| `AGENT_API_HOST` | No | `127.0.0.1` | Bind host. |
| `AGENT_API_PORT` | No | `8000` | HTTP port (1–65535). |
| `AGENT_API_BASE_URL` | No | `http://localhost:8000` | Public base URL of the API. |
| `DATABASE_URL` | No | `sqlite:///./data/ap_autopilot.db` | SQLAlchemy URL; relative SQLite paths are anchored at the repo root. |
| `DATA_DIR` | No | `./data` | Runtime data directory; relative paths are anchored at the repo root. |
| `SERVICE_API_TOKEN` | **Yes** | — | Service-to-service token (n8n → Agent API). Minimum 16 characters. |
| `CONSOLE_API_TOKEN` | **Yes** | — | Console token (local demo). Minimum 16 characters. |
| `LLM_PROVIDER` | No | `mock` | `mock` (offline, deterministic) or `openai_compatible` (Ollama/OpenAI-compatible). |
| `LLM_BASE_URL` | No | `http://localhost:11434/v1` | Base URL for the OpenAI-compatible provider. |
| `LLM_MODEL` | No | `qwen3.5:4b` | Model name for the provider. |
| `LLM_API_KEY` | No | (empty) | API key for paid/cloud providers; not needed for `mock` or local Ollama. |
| `AUTO_APPROVE_THRESHOLD` | No | `0.85` | Minimum extraction confidence for straight-through processing (0–1). |
| `AUTO_APPROVE_MAX_AMOUNT_CENTS` | No | `500000` | Invoices above $5,000.00 always require human review. |
| `PO_TOLERANCE_PERCENT` | No | `2` | Allowed unit-price deviation versus PO lines (percent). |

See [`.env.example`](../../.env.example) for the complete template. Never commit `.env`.

---

## Testing

All tests run offline — no network, no LLM provider, no paid API:

```bash
pip install -e ".[dev]"
ruff check src tests
pytest --cov=ap_agent_api --cov-report=term-missing
```

**Latest verified results (Stage 2):**

| Check | Result |
|---|---|
| ruff | Passed, 0 errors |
| pytest | 29 passed |
| Coverage (overall) | **86%** (394/458 statements) |
| config / db / models | 100% statement coverage |
| PDF extraction | 86% (encrypted/no-text branches exercised by fixtures) |
| main / middleware | 74–83% (exception paths and dispatch paths exercised in later stages) |

Test files in `tests/`:

| File | Focus |
|---|---|
| `test_config.py` | Env validation, required tokens, enum normalization, range checks, secret masking |
| `test_pdf.py` | Extraction of all 8 synthetic fixtures, empty/oversized/invalid/encrypted PDFs |
| `test_main.py` | Health probe, ROUTE_NOT_FOUND envelope, request ID echo/sanitization, no token leakage in logs |
| `test_db.py` | Invoice lifecycle, audit events, unique idempotency key constraint |

---

## Project Structure

```text
services/agent-api/\
├── pyproject.toml          # Packaging, dev dependencies, pytest config
├── README.md               # This file
├── src\ap_agent_api\
│   ├── __init__.py         # Package metadata
│   ├── __main__.py         # ``python -m ap_agent_api`` entry point
│   ├── config.py           # Pydantic settings (env + root .env fallback)
│   ├── logging_setup.py    # Structured JSON logging
│   ├── main.py             # FastAPI factory, health probe, error envelope
│   ├── models.py           # SQLAlchemy: Invoice, AuditEvent
│   ├── db.py               # Engine, session factory, init_db, SQLite pragmas
│   ├── pdf.py              # PDF validation and text extraction
│   └── middleware.py       # Request ID + JSON access logging
└── tests\
    ├── test_config.py
    ├── test_db.py
    ├── test_main.py
    └── test_pdf.py
```

---

## Related Documentation

- [Root README](../../README.md) — project overview, problem, architecture, roadmap
- [Architecture](../../docs/ARCHITECTURE.md) — AI agent design, guardrails, decision policy, ADRs
- [Security](../../docs/SECURITY.md) — secrets, authentication, prompt-injection defenses
- [ERP Simulator API](../../services/erp-sim/README.md) — the downstream system this API posts bills to

---

## Disclaimer

All company names, vendor records, tax identifiers, invoice numbers, addresses, emails and phone numbers are fictional and generated for demonstration purposes. No real client or customer data is used.
