import { describe, expect, it } from 'vitest';
import { buildBillPayload, buildTestApp, postBill, withAuth } from './helpers.js';

describe('admin reset endpoint', () => {
  it('restores seed data, clears idempotency keys and reports counts', async () => {
    const { api } = buildTestApp();

    await postBill(api, buildBillPayload(), 'reset-key-0001').expect(201);
    await withAuth(api().post('/api/notifications'))
      .send({ subject: 'Before reset', message: 'This notification should be cleared.' })
      .expect(201);

    const before = await withAuth(api().get('/api/bills')).expect(200);
    expect(before.body.meta.count).toBe(2);

    const reset = await withAuth(api().post('/api/admin/reset')).expect(200);
    expect(reset.body.data).toEqual({
      reset: true,
      counts: { vendors: 5, purchase_orders: 5, bills: 1, notifications: 0 },
    });

    const bills = await withAuth(api().get('/api/bills')).expect(200);
    expect(bills.body.meta.count).toBe(1);
    expect(bills.body.data[0].id).toBe('BILL-2026-0001');

    const po = await withAuth(api().get('/api/purchase-orders/PO-2026-1001')).expect(200);
    expect(po.body.data).toMatchObject({ status: 'open', billed_cents: 0, remaining_cents: 264000 });

    const notifications = await withAuth(api().get('/api/notifications')).expect(200);
    expect(notifications.body.meta.count).toBe(0);

    // The old idempotency key is gone, so the same key is treated as a fresh request.
    const after = await postBill(api, buildBillPayload(), 'reset-key-0001').expect(201);
    expect(after.body.meta).toEqual({ idempotent_replay: false });
  });

  it('is disabled when ALLOW_RESET is false', async () => {
    const { api } = buildTestApp({ allowReset: false });

    const res = await withAuth(api().post('/api/admin/reset')).expect(403);

    expect(res.body.error.code).toBe('RESET_DISABLED');
  });
});
