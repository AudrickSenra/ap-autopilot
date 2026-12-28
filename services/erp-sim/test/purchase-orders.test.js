import { beforeEach, describe, expect, it } from 'vitest';
import { buildTestApp, withAuth } from './helpers.js';

describe('purchase orders API', () => {
  let api;

  beforeEach(() => {
    ({ api } = buildTestApp());
  });

  it('lists seeded purchase orders with computed balances', async () => {
    const res = await withAuth(api().get('/api/purchase-orders')).expect(200);

    expect(res.body.meta).toEqual({ count: 5 });
    expect(res.body.data.map((po) => po.po_number)).toEqual([
      'PO-2026-1001',
      'PO-2026-1002',
      'PO-2026-1003',
      'PO-2026-1004',
      'PO-2026-1005',
    ]);

    const po1004 = res.body.data.find((po) => po.po_number === 'PO-2026-1004');
    expect(po1004).toMatchObject({
      vendor_id: 'V-1004',
      vendor_name: 'Summit Ridge Components LLC',
      status: 'partially_billed',
      subtotal_cents: 240000,
      estimated_tax_cents: 19200,
      authorized_total_cents: 259200,
      billed_cents: 103680,
      remaining_cents: 155520,
    });
    expect(po1004.line_items).toHaveLength(2);

    const po1001 = res.body.data.find((po) => po.po_number === 'PO-2026-1001');
    expect(po1001).toMatchObject({
      status: 'open',
      billed_cents: 0,
      remaining_cents: 264000,
      authorized_total_cents: 264000,
    });
  });

  it('filters purchase orders by vendor and status', async () => {
    const byVendor = await withAuth(api().get('/api/purchase-orders').query({ vendor_id: 'V-1001' })).expect(200);
    expect(byVendor.body.meta.count).toBe(2);
    expect(byVendor.body.data.map((po) => po.po_number)).toEqual(['PO-2026-1001', 'PO-2026-1005']);

    const byStatus = await withAuth(api().get('/api/purchase-orders').query({ status: 'partially_billed' })).expect(200);
    expect(byStatus.body.meta.count).toBe(1);
    expect(byStatus.body.data[0].po_number).toBe('PO-2026-1004');

    const combined = await withAuth(
      api().get('/api/purchase-orders').query({ vendor_id: 'V-1004', status: 'partially_billed' }),
    ).expect(200);
    expect(combined.body.meta.count).toBe(1);
    expect(combined.body.data[0].po_number).toBe('PO-2026-1004');
  });

  it('returns a single purchase order by number (case-insensitive)', async () => {
    const res = await withAuth(api().get('/api/purchase-orders/po-2026-1002')).expect(200);

    expect(res.body.data).toMatchObject({
      po_number: 'PO-2026-1002',
      vendor_id: 'V-1002',
      vendor_name: 'Acme Cloud Services Inc.',
      status: 'open',
      subtotal_cents: 360000,
      estimated_tax_cents: 28800,
      authorized_total_cents: 388800,
      remaining_cents: 388800,
    });
  });

  it('returns 404 for an unknown purchase order', async () => {
    const res = await withAuth(api().get('/api/purchase-orders/PO-2026-9999')).expect(404);

    expect(res.body.error).toMatchObject({ code: 'PO_NOT_FOUND' });
    expect(res.body.error.message).toContain('PO-2026-9999');
  });

  it('rejects invalid status filters', async () => {
    const res = await withAuth(api().get('/api/purchase-orders?status=pending')).expect(422);

    expect(res.body.error.code).toBe('VALIDATION_ERROR');
    expect(res.body.error.details).toEqual(
      expect.arrayContaining([expect.objectContaining({ path: 'status' })]),
    );
  });
});
