import request from 'supertest';
import { createApp } from '../src/app.js';
import { createLogger } from '../src/logger.js';

export const TEST_API_KEY = 'test-api-key-1234567890';

export function buildTestApp(configOverrides = {}) {
  const config = {
    serviceName: 'erp-sim',
    version: '0.1.0-test',
    port: 0,
    apiKey: TEST_API_KEY,
    allowReset: true,
    logLevel: 'silent',
    ...configOverrides,
  };
  const logger = createLogger({ level: 'silent' });
  const app = createApp({ config, logger });
  return { app, config, api: () => request(app) };
}

export function withAuth(requestBuilder, apiKey = TEST_API_KEY) {
  return requestBuilder.set('X-API-Key', apiKey);
}

export function postBill(api, payload, idempotencyKey, apiKey = TEST_API_KEY) {
  return withAuth(
    api().post('/api/bills').set('Idempotency-Key', idempotencyKey).send(payload),
    apiKey,
  );
}

export function buildBillPayload(overrides = {}) {
  return {
    vendor_id: 'V-1001',
    invoice_number: 'INV-NW-3101',
    invoice_date: '2026-12-01',
    due_date: '2026-12-31',
    currency: 'USD',
    po_number: 'PO-2026-1001',
    line_items: [
      { description: 'Ergonomic office chairs', quantity: 10, unit_price_cents: 18000, amount_cents: 180000 },
      { description: 'Standing desk converters', quantity: 5, unit_price_cents: 12000, amount_cents: 60000 },
    ],
    subtotal_cents: 240000,
    tax_cents: 24000,
    total_cents: 264000,
    source_invoice_id: 'inv-demo-0001',
    ...overrides,
  };
}

export function buildSummitRidgePayload(overrides = {}) {
  return {
    vendor_id: 'V-1004',
    invoice_number: 'INV-SR-2045',
    invoice_date: '2026-12-02',
    due_date: '2027-01-01',
    currency: 'USD',
    po_number: 'PO-2026-1004',
    line_items: [
      { description: 'Industrial sensors - model SR-100', quantity: 8, unit_price_cents: 9500, amount_cents: 76000 },
      { description: 'Cable assemblies - 2m', quantity: 8, unit_price_cents: 2500, amount_cents: 20000 },
    ],
    subtotal_cents: 96000,
    tax_cents: 7680,
    total_cents: 103680,
    source_invoice_id: 'inv-demo-0004',
    ...overrides,
  };
}

export function buildBlueHarborPayload(overrides = {}) {
  return {
    vendor_id: 'V-1003',
    invoice_number: 'INV-BH-8841',
    invoice_date: '2026-12-03',
    due_date: '2026-12-18',
    currency: 'USD',
    po_number: 'PO-2026-1003',
    line_items: [
      { description: 'Regional freight - December cycle', quantity: 1, unit_price_cents: 210000, amount_cents: 210000 },
      { description: 'Fuel surcharge', quantity: 1, unit_price_cents: 15000, amount_cents: 15000 },
    ],
    subtotal_cents: 225000,
    tax_cents: 18000,
    total_cents: 243000,
    source_invoice_id: 'inv-demo-0002',
    ...overrides,
  };
}

export function buildAcmePayload(overrides = {}) {
  return {
    vendor_id: 'V-1002',
    invoice_number: 'INV-AC-7701',
    invoice_date: '2026-12-04',
    due_date: '2027-01-03',
    currency: 'USD',
    po_number: 'PO-2026-1002',
    line_items: [
      {
        description: 'Cloud compute - reserved instance (annual)',
        quantity: 1,
        unit_price_cents: 360000,
        amount_cents: 360000,
      },
    ],
    subtotal_cents: 360000,
    tax_cents: 28800,
    total_cents: 388800,
    source_invoice_id: 'inv-demo-0005',
    ...overrides,
  };
}
