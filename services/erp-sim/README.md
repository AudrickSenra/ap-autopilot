# ERP Simulator (`erp-sim`)

A small, realistic **simulated ERP** used by AP Autopilot as the downstream system of record. It exposes vendors, purchase orders, bills and a notification outbox over HTTP so that n8n workflows and the Python AP Agent can perform real REST integrations against deterministic, fictional data.

- **Stack:** Node.js (ESM), Express 5, Zod 4, Pino 10
- **Tests:** Vitest 5 + Supertest 7 (60 tests, offline)
- **State:** in-memory, deterministic seed data; resets on restart (or via `POST /api/admin/reset` when enabled)

> All vendors, tax IDs, purchase orders, invoices, emails and phones are fictional. State is intentionally ephemeral — this is a test double for enterprise systems, not a real ERP.

---

## Features

- **Vendor master:** list/filter vendors (`name`, `tax_id`, `active`) and fetch by ID.
- **Purchase orders:** line items, authorized total, `billed_cents`, `remaining_cents` and status (`open`, `partially_billed`, `closed`) computed from posted bills.
- **Bills:** idempotent posting with `Idempotency-Key`, duplicate invoice detection, PO balance enforcement, arithmetic consistency checks and sequential bill numbers.
- **Notifications outbox:** records alerts and review requests emitted by n8n (newest first, filterable).
- **Security:** API-key auth on all `/api/*` routes with timing-safe comparison; secrets only via environment variables.
- **Observability:** one structured JSON log line per request with request ID, status and latency; no bodies or secrets logged.
- **Consistent errors:** stable error codes, optional structured details and a `request_id` for correlation.
- **Demo reset:** resets seed data for repeatable demos and tests; disabled by default outside local environments.

---

## Quick Start

From the repository root:

```bash
cp .env.example .env
cd services/erp-sim
npm ci
npm run dev
```

The server listens on `http://localhost:4000`. It reads the repository-root `.env` automatically; variables already present in the process environment take precedence.

```bash
curl http://localhost:4000/health
```

Expected response:

```json
{
  "status": "ok",
  "service": "erp-sim",
  "version": "0.1.0",
  "uptime_seconds": 1,
  "timestamp": "2026-12-28T19:27:03.042Z"
}
```

Production-style start: `npm start`.

---

## Configuration

| Variable | Required | Default | Description |
|---|---|---|---|
| `ERP_SIM_PORT` | No | `4000` | HTTP port (strict integer between 1 and 65535). |
| `ERP_API_KEY` | **Yes** | — | API key expected in `X-API-Key` for every `/api/*` request. Minimum 8 characters; startup fails fast if missing or invalid. |
| `ALLOW_RESET` | No | `false` | Enables `POST /api/admin/reset` when set to `1`, `true`, `yes` or `on`. |
| `LOG_LEVEL` | No | `info` | Pino level: `trace`, `debug`, `info`, `warn`, `error`, `silent`. |
| `APP_ENV` | No | `development` | Included in the startup log. |

Secrets are read from the environment or the gitignored `.env` file. No credentials are hardcoded in source or tests beyond explicit non-production test values.

---

## Authentication

Every `/api/*` route requires:

```http
X-API-Key: <ERP_API_KEY>
```

- Missing header → `401 UNAUTHORIZED` (`Missing API key...`).
- Wrong key → `401 UNAUTHORIZED` (`Invalid API key.`).
- Keys are compared using SHA-256 digests and `crypto.timingSafeEqual`.
- `GET /health` is public so container orchestrators can probe it without credentials.

---

## Conventions

**Success envelope**

```json
{ "data": { }, "meta": { } }
```

- Single resources return `{ "data": { ... } }`.
- Collections return `{ "data": [ ... ], "meta": { "count": 3 } }`.
- `POST /api/bills` returns `{ "data": { "bill": { ... }, "purchase_order": { ... } }, "meta": { "idempotent_replay": false } }`.

**Error envelope**

```json
{
  "error": {
    "code": "MACHINE_READABLE_CODE",
    "message": "Human readable explanation.",
    "details": {}
  },
  "request_id": "d907b572-0af9-4034-a127-1db6952cb116"
}
```

`details` is omitted when there is nothing structured to add. Validation errors include an array of `{ path, code, message }` items.

**Request IDs**

Send `X-Request-Id` (1-64 chars: letters, digits, `.`, `_`, `-`) to correlate logs; otherwise the service generates a UUID. The final request ID is always returned in the `X-Request-Id` response header and in `request_id` on errors.

**Money**

All monetary values are **integer cents** (`264000` = `$2,640.00`). Floating-point values are rejected by schema validation. Supported currencies: `USD`, `EUR`, `GBP`.

---

## Endpoints

### Health

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness probe. |

### Vendors

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/vendors` | API key | List vendors sorted by name. Query filters: `name` (partial, case-insensitive), `tax_id` (exact, case-insensitive), `active` (`true` / `false`). |
| `GET` | `/api/vendors/:vendorId` | API key | Fetch a vendor by ID (case-insensitive). `404 VENDOR_NOT_FOUND` if missing. |

Example:

```bash
curl -s "http://localhost:4000/api/vendors?active=true&name=northwind" \
  -H "X-API-Key: $ERP_API_KEY"
```

### Purchase Orders

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/purchase-orders` | API key | List POs with line items and live balances. Query filters: `vendor_id`, `status` (`open`, `partially_billed`, `closed`). |
| `GET` | `/api/purchase-orders/:poNumber` | API key | Fetch a PO by number (case-insensitive). `404 PO_NOT_FOUND` if missing. |

Each PO includes: `po_number`, `vendor_id`, `vendor_name`, `currency`, `issue_date`, `expected_delivery_date`, `notes`, `line_items[]`, `subtotal_cents`, `estimated_tax_cents`, `authorized_total_cents`, `billed_cents`, `remaining_cents`, `status`.

### Bills

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/bills` | API key | List posted bills. Query filters: `vendor_id`, `invoice_number` (case-insensitive). |
| `GET` | `/api/bills/:billId` | API key | Fetch a bill by ID (case-insensitive). `404 BILL_NOT_FOUND` if missing. |
| `POST` | `/api/bills` | API key + `Idempotency-Key` | Post a bill. Returns `201` on creation and `200` on an idempotent replay. |

#### `POST /api/bills`

Headers:

```http
X-API-Key: <ERP_API_KEY>
Idempotency-Key: <1-128 chars: letters, digits, ".", "_", ":" or "-">
Content-Type: application/json
```

Body schema (validated with Zod):

| Field | Type | Rules |
|---|---|---|
| `vendor_id` | string | Required, matches an active vendor. |
| `invoice_number` | string | Required, 1-64 chars. Duplicate detection is case- and whitespace-insensitive per vendor. |
| `invoice_date` | string | Required, real calendar date `YYYY-MM-DD`. |
| `due_date` | string | Required, real calendar date `YYYY-MM-DD`, on or after `invoice_date`. |
| `currency` | enum | `USD`, `EUR` or `GBP`; must match the PO currency. |
| `po_number` | string | Required; PO must exist and belong to `vendor_id`. |
| `line_items` | array | 1-100 items: `description` (1-300 chars), `quantity` (integer ≥ 1), `unit_price_cents` (integer ≥ 0), `amount_cents` (integer ≥ 0). |
| `subtotal_cents` | integer | ≥ 0, must equal the sum of line `amount_cents`. |
| `tax_cents` | integer | ≥ 0. |
| `total_cents` | integer | ≥ 0, must equal `subtotal_cents + tax_cents` and must not exceed the PO `remaining_cents`. |
| `source_invoice_id` | string \| null | Optional traceability ID from the Agent API (max 128 chars). |

Example request:

```bash
curl -s -X POST http://localhost:4000/api/bills \
  -H "X-API-Key: $ERP_API_KEY" \
  -H "Idempotency-Key: invoice-demo-0001" \
  -H "Content-Type: application/json" \
  -d '{
    "vendor_id": "V-1001",
    "invoice_number": "INV-NW-3101",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "USD",
    "po_number": "PO-2026-1001",
    "line_items": [
      { "description": "Ergonomic office chairs", "quantity": 10, "unit_price_cents": 18000, "amount_cents": 180000 },
      { "description": "Standing desk converters", "quantity": 5, "unit_price_cents": 12000, "amount_cents": 60000 }
    ],
    "subtotal_cents": 240000,
    "tax_cents": 24000,
    "total_cents": 264000,
    "source_invoice_id": "inv-demo-0001"
  }'
```

Response (`201 Created`):

```json
{
  "data": {
    "bill": {
      "id": "BILL-2026-0002",
      "vendor_id": "V-1001",
      "invoice_number": "INV-NW-3101",
      "invoice_date": "2026-12-01",
      "due_date": "2026-12-31",
      "currency": "USD",
      "po_number": "PO-2026-1001",
      "line_items": [
        { "description": "Ergonomic office chairs", "quantity": 10, "unit_price_cents": 18000, "amount_cents": 180000 },
        { "description": "Standing desk converters", "quantity": 5, "unit_price_cents": 12000, "amount_cents": 60000 }
      ],
      "subtotal_cents": 240000,
      "tax_cents": 24000,
      "total_cents": 264000,
      "status": "posted",
      "source_invoice_id": "inv-demo-0001",
      "created_at": "2026-12-28T19:27:03.176Z",
      "vendor_name": "Northwind Office Supplies LLC"
    },
    "purchase_order": {
      "po_number": "PO-2026-1001",
      "vendor_id": "V-1001",
      "currency": "USD",
      "status": "closed",
      "authorized_total_cents": 264000,
      "billed_cents": 264000,
      "remaining_cents": 0
    }
  },
  "meta": { "idempotent_replay": false }
}
```

**Validation order**

1. `Idempotency-Key` header presence and format (400).
2. Idempotency lookup: same key + same payload → replay the original response with `200`; same key + different payload → `409 IDEMPOTENCY_KEY_REUSED`.
3. Vendor exists (`422 VENDOR_NOT_FOUND`) and is active (`422 VENDOR_INACTIVE`).
4. PO exists (`422 PO_NOT_FOUND`), belongs to the vendor (`422 PO_VENDOR_MISMATCH`) and uses the same currency (`422 CURRENCY_MISMATCH`).
5. Duplicate invoice for the same vendor (`409 DUPLICATE_BILL`).
6. PO is still open (`409 PO_NOT_OPEN`) and can cover the total (`409 PO_REMAINING_EXCEEDED`).
7. Line arithmetic, subtotal and total consistency (`422 INVOICE_TOTALS_MISMATCH`).
8. Due date is not before invoice date (`422 INVALID_DUE_DATE`).
9. Bill is created, PO balances are updated and the response is stored for idempotent replays.

**Idempotency semantics**

- The idempotency record stores a SHA-256 hash of the parsed payload and a snapshot of the response.
- Replaying the same key and payload returns the original bill and PO snapshot (`200`, `meta.idempotent_replay = true`) without touching balances.
- Reusing a key with a different payload is rejected (`409 IDEMPOTENCY_KEY_REUSED`).
- A different key with the same vendor + invoice number is rejected as a duplicate invoice (`409 DUPLICATE_BILL`).
- Idempotency records are cleared on restart and on `POST /api/admin/reset`.

### Notifications Outbox

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/notifications` | API key | List notifications newest first. Query: `limit` (integer 1-200, default 50), `type` (`INFO`, `SUCCESS`, `WARNING`, `ERROR`). |
| `POST` | `/api/notifications` | API key | Record a notification. Returns `201`. |

`POST` body:

| Field | Type | Rules |
|---|---|---|
| `type` | enum | Optional, default `INFO`: `INFO`, `SUCCESS`, `WARNING`, `ERROR`. |
| `invoice_id` | string \| null | Optional reference to an Agent API invoice. |
| `recipient` | string | Optional, default `ap-team` (e.g., a team or email address). |
| `subject` | string | Required, 1-200 chars. |
| `message` | string | Required, 1-2000 chars. |
| `metadata` | object | Optional free-form metadata. |

### Admin

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/admin/reset` | API key + `ALLOW_RESET=true` | Restores seed data, clears notifications and idempotency records. Returns `{ "data": { "reset": true, "counts": { ... } } }`. |

When `ALLOW_RESET` is `false` (default), the route returns `403 RESET_DISABLED`. Keep it disabled outside local demos and tests.

---

## Error Codes

| HTTP | Code | Where / meaning |
|---|---|---|
| 400 | `IDEMPOTENCY_KEY_REQUIRED` | `POST /api/bills` without `Idempotency-Key`. |
| 400 | `INVALID_IDEMPOTENCY_KEY` | Key fails the allowed format/length rules. |
| 400 | `INVALID_JSON` | Request body is not valid JSON. |
| 401 | `UNAUTHORIZED` | Missing or invalid `X-API-Key`. |
| 403 | `RESET_DISABLED` | `POST /api/admin/reset` while `ALLOW_RESET` is false. |
| 404 | `ROUTE_NOT_FOUND` | Unknown route. |
| 404 | `VENDOR_NOT_FOUND` / `PO_NOT_FOUND` / `BILL_NOT_FOUND` | Lookup by ID/number failed on a `GET` route. |
| 409 | `IDEMPOTENCY_KEY_REUSED` | Same `Idempotency-Key` sent with a different payload. |
| 409 | `DUPLICATE_BILL` | An invoice with the same vendor + invoice number already exists. `details.existing_bill_id` is included. |
| 409 | `PO_NOT_OPEN` | PO status is `closed` (or otherwise not billable). |
| 409 | `PO_REMAINING_EXCEEDED` | Bill total exceeds the PO remaining balance. |
| 413 | `PAYLOAD_TOO_LARGE` | JSON body exceeds 100 KB. |
| 422 | `VALIDATION_ERROR` | Zod schema failure (body or query); `details` lists field issues. |
| 422 | `VENDOR_NOT_FOUND` / `VENDOR_INACTIVE` | `POST /api/bills` references an unknown or inactive vendor. |
| 422 | `PO_NOT_FOUND` | `POST /api/bills` references an unknown PO number. |
| 422 | `PO_VENDOR_MISMATCH` | PO belongs to another vendor. |
| 422 | `CURRENCY_MISMATCH` | Bill currency differs from PO currency. |
| 422 | `INVOICE_TOTALS_MISMATCH` | Line, subtotal or total arithmetic is inconsistent; `details.mismatches` lists differences. |
| 422 | `INVALID_DUE_DATE` | `due_date` is earlier than `invoice_date`. |
| 500 | `INTERNAL_ERROR` | Unexpected error (details logged server-side, never returned). |

---

## Seed Data

All data below is fictional and deterministic.

### Vendors

| ID | Name | Tax ID | Payment terms | Active |
|---|---|---|---|---|
| `V-1001` | Northwind Office Supplies LLC | `DEMO-TX-1001` | NET30 | Yes |
| `V-1002` | Acme Cloud Services Inc. | `DEMO-TX-1002` | NET30 | Yes |
| `V-1003` | Blue Harbor Logistics Ltd. | `DEMO-TX-1003` | NET15 | Yes |
| `V-1004` | Summit Ridge Components LLC | `DEMO-TX-1004` | NET30 | Yes |
| `V-1005` | Cascade Print Co. | `DEMO-TX-1005` | NET30 | No (inactive) |

### Purchase Orders (initial state)

| PO | Vendor | Authorized total | Billed | Remaining | Status |
|---|---|---|---|---|---|
| `PO-2026-1001` | V-1001 | 264,000¢ ($2,640.00) | 0 | 264,000¢ | `open` |
| `PO-2026-1002` | V-1002 | 388,800¢ ($3,888.00) | 0 | 388,800¢ | `open` |
| `PO-2026-1003` | V-1003 | 243,000¢ ($2,430.00) | 0 | 243,000¢ | `open` |
| `PO-2026-1004` | V-1004 | 259,200¢ ($2,592.00) | 103,680¢ | 155,520¢ | `partially_billed` |
| `PO-2026-1005` | V-1001 | 924,000¢ ($9,240.00) | 0 | 924,000¢ | `open` |

### Existing Bill

| Bill | Vendor | Invoice | PO | Total | Purpose |
|---|---|---|---|---|---|
| `BILL-2026-0001` | V-1004 | `INV-SR-2044` | `PO-2026-1004` | 103,680¢ ($1,036.80) | Makes `PO-2026-1004` partially billed and serves as the duplicate-invoice fixture. |

---

## Project Structure

```text
services/erp-sim/
├── src/
│   ├── index.js              # Process bootstrap, env loading, graceful shutdown
│   ├── app.js                # Express app factory (testable without listening)
│   ├── config.js             # Strict environment parsing + root .env loader
│   ├── logger.js             # Pino JSON logger with redaction
│   ├── errors.js             # AppError class
│   ├── schemas.js            # Zod request schemas
│   ├── store.js              # In-memory domain logic (bills, POs, idempotency, outbox)
│   ├── utils.js              # Normalization, hashing, date helper
│   ├── data/seed.js          # Deterministic fictional seed data
│   ├── middleware/           # requestContext, apiKeyAuth, errorHandler
│   └── routes/               # health, vendors, purchaseOrders, bills, notifications, admin
├── test/                     # Vitest + Supertest suites and helpers
├── Dockerfile  .dockerignore # Container image for Stage 6 Compose integration
├── package.json  package-lock.json  eslint.config.js  vitest.config.js
└── README.md
```

---

## Testing

```bash
npm run lint          # ESLint 10
npm test              # 60 tests, 8 files
npm run test:coverage # V8 coverage (text summary + HTML report in coverage/)
```

Test suites:

| File | Coverage focus |
|---|---|
| `config.test.js` | Env validation, required API key, boolean parsing, strict port parsing |
| `health.test.js` | Health endpoint, request ID echo/sanitization, 404 envelope |
| `auth.test.js` | All protected routes reject missing/wrong keys; valid key accepted |
| `vendors.test.js` | Listing, sorting, filters, lookup, 404, invalid query params |
| `purchase-orders.test.js` | Balances computed from seed bills, filters, lookup, errors |
| `bills.test.js` | Posting, PO balance updates, idempotent replay, key reuse, duplicates, vendor/PO/currency rules, balance limits, arithmetic, dates, schema validation, invalid JSON, sequential IDs |
| `notifications.test.js` | Defaults, custom fields, ordering, pagination, filters, validation |
| `admin.test.js` | Reset behavior, idempotency clearing, disabled reset |

The suite is fully offline and uses no external credentials.

---

## Design Notes and Limitations

- **In-memory state:** bills, notifications and idempotency records are lost on restart. This is intentional for a deterministic portfolio demo; persistence belongs to a real ERP.
- **Single process:** no locking is required for the in-memory store; a production service would use a database and transactions.
- **Quantity granularity:** line-item quantities are positive integers in this simulator.
- **No line-level PO price comparison:** unit-price tolerance and PO line matching are enforced by the AP Agent policy engine, not the ERP simulator (the ERP enforces ownership, status, budget and arithmetic).
- **Notifications:** the outbox replaces real Slack/email delivery for local demos; n8n writes to it and the Review Console displays it.
- **Docker:** a production-style Dockerfile is included and will be exercised by Docker Compose in Stage 6.

---

## Related Documentation

- [Root README](../../README.md)
- [Architecture](../../docs/ARCHITECTURE.md)
- [Security](../../docs/SECURITY.md)
