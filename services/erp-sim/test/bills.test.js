import { beforeEach, describe, expect, it } from 'vitest';
import {
  buildAcmePayload,
  buildBillPayload,
  buildBlueHarborPayload,
  buildSummitRidgePayload,
  buildTestApp,
  postBill,
  withAuth,
} from './helpers.js';

const BILL_ID_PATTERN = /^BILL-\d{4}-\d{4}$/;

describe('bills API', () => {
  let api;

  beforeEach(() => {
    ({ api } = buildTestApp());
  });

  it('returns the seeded bill and supports filters and lookups', async () => {
    const res = await withAuth(api().get('/api/bills')).expect(200);

    expect(res.body.meta).toEqual({ count: 1 });
    expect(res.body.data[0]).toMatchObject({
      id: 'BILL-2026-0001',
      vendor_id: 'V-1004',
      vendor_name: 'Summit Ridge Components LLC',
      invoice_number: 'INV-SR-2044',
      po_number: 'PO-2026-1004',
      currency: 'USD',
      status: 'posted',
      subtotal_cents: 96000,
      tax_cents: 7680,
      total_cents: 103680,
    });

    const byVendor = await withAuth(api().get('/api/bills').query({ vendor_id: 'V-1004' })).expect(200);
    expect(byVendor.body.meta.count).toBe(1);

    const byInvoice = await withAuth(api().get('/api/bills').query({ invoice_number: ' inv-sr-2044 ' })).expect(200);
    expect(byInvoice.body.meta.count).toBe(1);

    const none = await withAuth(api().get('/api/bills').query({ vendor_id: 'V-1001' })).expect(200);
    expect(none.body.meta.count).toBe(0);

    const single = await withAuth(api().get('/api/bills/bill-2026-0001')).expect(200);
    expect(single.body.data.id).toBe('BILL-2026-0001');

    const missing = await withAuth(api().get('/api/bills/BILL-2026-9999')).expect(404);
    expect(missing.body.error.code).toBe('BILL_NOT_FOUND');
  });

  it('posts a valid bill, updates the PO balance and replays idempotent retries', async () => {
    const payload = buildBillPayload();

    const first = await postBill(api, payload, 'invoice-demo-0001').expect(201);
    const bill = first.body.data.bill;

    expect(bill).toMatchObject({
      vendor_id: 'V-1001',
      vendor_name: 'Northwind Office Supplies LLC',
      invoice_number: 'INV-NW-3101',
      po_number: 'PO-2026-1001',
      status: 'posted',
      subtotal_cents: 240000,
      tax_cents: 24000,
      total_cents: 264000,
      source_invoice_id: 'inv-demo-0001',
    });
    expect(bill.id).toMatch(BILL_ID_PATTERN);
    expect(bill.id).not.toBe('BILL-2026-0001');
    expect(first.body.meta).toEqual({ idempotent_replay: false });
    expect(first.body.data.purchase_order).toEqual({
      po_number: 'PO-2026-1001',
      vendor_id: 'V-1001',
      currency: 'USD',
      status: 'closed',
      authorized_total_cents: 264000,
      billed_cents: 264000,
      remaining_cents: 0,
    });

    const po = await withAuth(api().get('/api/purchase-orders/PO-2026-1001')).expect(200);
    expect(po.body.data).toMatchObject({ status: 'closed', billed_cents: 264000, remaining_cents: 0 });

    const replay = await postBill(api, payload, 'invoice-demo-0001').expect(200);
    expect(replay.body.meta).toEqual({ idempotent_replay: true });
    expect(replay.body.data).toEqual(first.body.data);

    const bills = await withAuth(api().get('/api/bills')).expect(200);
    expect(bills.body.meta.count).toBe(2);
  });

  it('rejects reuse of an idempotency key with a different payload', async () => {
    await postBill(api, buildBillPayload(), 'invoice-demo-0002').expect(201);

    const res = await postBill(
      api,
      buildBillPayload({ invoice_number: 'INV-NW-3999' }),
      'invoice-demo-0002',
    ).expect(409);

    expect(res.body.error.code).toBe('IDEMPOTENCY_KEY_REUSED');

    const bills = await withAuth(api().get('/api/bills')).expect(200);
    expect(bills.body.meta.count).toBe(2);
  });

  it('rejects duplicate invoice numbers for the same vendor regardless of casing or spacing', async () => {
    const res = await postBill(
      api,
      buildSummitRidgePayload({ invoice_number: ' inv-sr-2044 ' }),
      'invoice-dup-0001',
    ).expect(409);

    expect(res.body.error.code).toBe('DUPLICATE_BILL');
    expect(res.body.error.details).toEqual({
      existing_bill_id: 'BILL-2026-0001',
      invoice_number: 'INV-SR-2044',
      vendor_id: 'V-1004',
    });

    const bills = await withAuth(api().get('/api/bills')).expect(200);
    expect(bills.body.meta.count).toBe(1);
  });

  it('requires a valid Idempotency-Key header', async () => {
    const missing = await withAuth(api().post('/api/bills').send(buildBillPayload())).expect(400);
    expect(missing.body.error.code).toBe('IDEMPOTENCY_KEY_REQUIRED');

    const invalid = await postBill(api, buildBillPayload(), 'bad key with spaces').expect(400);
    expect(invalid.body.error.code).toBe('INVALID_IDEMPOTENCY_KEY');

    const tooLong = await postBill(api, buildBillPayload(), 'x'.repeat(129)).expect(400);
    expect(tooLong.body.error.code).toBe('INVALID_IDEMPOTENCY_KEY');
  });

  it('rejects unknown and inactive vendors', async () => {
    const unknown = await postBill(
      api,
      buildBillPayload({ vendor_id: 'V-9999' }),
      'vendor-check-0001',
    ).expect(422);
    expect(unknown.body.error.code).toBe('VENDOR_NOT_FOUND');

    const inactive = await postBill(
      api,
      buildBillPayload({ vendor_id: 'V-1005' }),
      'vendor-check-0002',
    ).expect(422);
    expect(inactive.body.error.code).toBe('VENDOR_INACTIVE');
  });

  it('rejects missing, mismatched or foreign-currency purchase orders', async () => {
    const missingPo = await postBill(
      api,
      buildBillPayload({ po_number: 'PO-2026-9999' }),
      'po-check-0001',
    ).expect(422);
    expect(missingPo.body.error.code).toBe('PO_NOT_FOUND');

    const vendorMismatch = await postBill(
      api,
      buildBillPayload({ vendor_id: 'V-1002' }),
      'po-check-0002',
    ).expect(422);
    expect(vendorMismatch.body.error.code).toBe('PO_VENDOR_MISMATCH');

    const currencyMismatch = await postBill(
      api,
      buildBillPayload({ currency: 'EUR' }),
      'po-check-0003',
    ).expect(422);
    expect(currencyMismatch.body.error.code).toBe('CURRENCY_MISMATCH');
  });

  it('rejects bills that exceed the remaining purchase order amount', async () => {
    const res = await postBill(
      api,
      buildSummitRidgePayload({
        invoice_number: 'INV-SR-2045',
        line_items: [
          {
            description: 'Bulk sensor order',
            quantity: 1,
            unit_price_cents: 155521,
            amount_cents: 155521,
          },
        ],
        subtotal_cents: 155521,
        tax_cents: 0,
        total_cents: 155521,
      }),
      'po-exceeded-0001',
    ).expect(409);

    expect(res.body.error.code).toBe('PO_REMAINING_EXCEEDED');
    expect(res.body.error.details).toEqual({
      po_number: 'PO-2026-1004',
      remaining_cents: 155520,
      total_cents: 155521,
    });
  });

  it('rejects bills against a fully billed purchase order', async () => {
    await postBill(api, buildBillPayload(), 'close-po-0001').expect(201);

    const res = await postBill(
      api,
      buildBillPayload({ invoice_number: 'INV-NW-3199', source_invoice_id: 'inv-demo-0099' }),
      'close-po-0002',
    ).expect(409);

    expect(res.body.error.code).toBe('PO_NOT_OPEN');
  });

  it('rejects internally inconsistent bill totals (defense in depth)', async () => {
    const totalMismatch = await postBill(
      api,
      buildBillPayload({ invoice_number: 'INV-NW-3200', total_cents: 260000 }),
      'math-check-0001',
    ).expect(422);

    expect(totalMismatch.body.error.code).toBe('INVOICE_TOTALS_MISMATCH');
    expect(totalMismatch.body.error.details.mismatches).toEqual([
      { field: 'total_cents', expected_cents: 264000, actual_cents: 260000 },
    ]);

    const lineMismatch = await postBill(
      api,
      buildBillPayload({
        invoice_number: 'INV-NW-3201',
        line_items: [
          { description: 'Ergonomic office chairs', quantity: 10, unit_price_cents: 18000, amount_cents: 179999 },
          { description: 'Standing desk converters', quantity: 5, unit_price_cents: 12000, amount_cents: 60000 },
        ],
        subtotal_cents: 239999,
        tax_cents: 24000,
        total_cents: 263999,
      }),
      'math-check-0002',
    ).expect(422);

    expect(lineMismatch.body.error.code).toBe('INVOICE_TOTALS_MISMATCH');
    expect(lineMismatch.body.error.details.mismatches).toEqual([
      { field: 'line_items[0].amount_cents', expected_cents: 180000, actual_cents: 179999 },
    ]);
  });

  it('rejects bills whose due date precedes the invoice date', async () => {
    const res = await postBill(
      api,
      buildBillPayload({ invoice_number: 'INV-NW-3202', due_date: '2026-11-30' }),
      'date-check-0001',
    ).expect(422);

    expect(res.body.error).toEqual({
      code: 'INVALID_DUE_DATE',
      message: 'due_date must be on or after invoice_date.',
    });
  });

  it('rejects malformed payloads with structured validation details', async () => {
    const invalidPayloads = [
      ['empty body', {}],
      ['negative total', buildBillPayload({ total_cents: -1 })],
      ['fractional cents', buildBillPayload({ tax_cents: 24000.5 })],
      ['empty line items', buildBillPayload({ line_items: [] })],
      ['impossible calendar date', buildBillPayload({ invoice_date: '2026-02-30' })],
      ['unsupported currency', buildBillPayload({ currency: 'JPY' })],
      [
        'invalid line fields',
        buildBillPayload({
          line_items: [{ description: '', quantity: 0, unit_price_cents: -5, amount_cents: 0 }],
        }),
      ],
    ];

    let suffix = 0;
    for (const [label, payload] of invalidPayloads) {
      suffix += 1;
      const res = await postBill(api, payload, `invalid-payload-${suffix}`).expect(422);
      expect(res.body.error.code, label).toBe('VALIDATION_ERROR');
      expect(Array.isArray(res.body.error.details), label).toBe(true);
      expect(res.body.error.details.length, label).toBeGreaterThan(0);
    }

    const bills = await withAuth(api().get('/api/bills')).expect(200);
    expect(bills.body.meta.count).toBe(1);
  });

  it('returns 400 for malformed JSON bodies', async () => {
    const res = await withAuth(
      api()
        .post('/api/bills')
        .set('Idempotency-Key', 'invalid-json-0001')
        .set('Content-Type', 'application/json')
        .send('{"vendor_id": '),
    ).expect(400);

    expect(res.body.error.code).toBe('INVALID_JSON');
  });

  it('assigns sequential bill numbers and keeps filters accurate', async () => {
    const first = await postBill(api, buildBlueHarborPayload(), 'sequence-0001').expect(201);
    const second = await postBill(api, buildAcmePayload(), 'sequence-0002').expect(201);

    expect(first.body.data.bill.id).toMatch(/^BILL-\d{4}-0002$/);
    expect(second.body.data.bill.id).toMatch(/^BILL-\d{4}-0003$/);
    expect(second.body.data.purchase_order).toEqual({
      po_number: 'PO-2026-1002',
      vendor_id: 'V-1002',
      currency: 'USD',
      status: 'closed',
      authorized_total_cents: 388800,
      billed_cents: 388800,
      remaining_cents: 0,
    });

    const byInvoice = await withAuth(api().get('/api/bills').query({ invoice_number: 'inv-bh-8841' })).expect(200);
    expect(byInvoice.body.meta.count).toBe(1);
    expect(byInvoice.body.data[0].vendor_name).toBe('Blue Harbor Logistics Ltd.');

    const byVendor = await withAuth(api().get('/api/bills').query({ vendor_id: 'V-1002' })).expect(200);
    expect(byVendor.body.meta.count).toBe(1);

    const all = await withAuth(api().get('/api/bills')).expect(200);
    expect(all.body.meta.count).toBe(3);
  });
});
