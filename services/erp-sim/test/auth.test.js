import { describe, expect, it } from 'vitest';
import { buildBillPayload, buildTestApp, withAuth } from './helpers.js';

const protectedRequests = [
  ['GET /api/vendors', (api) => api().get('/api/vendors')],
  ['GET /api/vendors/:id', (api) => api().get('/api/vendors/V-1001')],
  ['GET /api/purchase-orders', (api) => api().get('/api/purchase-orders')],
  ['GET /api/purchase-orders/:poNumber', (api) => api().get('/api/purchase-orders/PO-2026-1001')],
  ['GET /api/bills', (api) => api().get('/api/bills')],
  ['GET /api/bills/:id', (api) => api().get('/api/bills/BILL-2026-0001')],
  [
    'POST /api/bills',
    (api) =>
      api()
        .post('/api/bills')
        .set('Idempotency-Key', 'auth-check-0001')
        .send(buildBillPayload({ invoice_number: 'INV-AUTH-0001' })),
  ],
  ['GET /api/notifications', (api) => api().get('/api/notifications')],
  [
    'POST /api/notifications',
    (api) => api().post('/api/notifications').send({ subject: 'Auth check', message: 'Should not be created.' }),
  ],
  ['POST /api/admin/reset', (api) => api().post('/api/admin/reset')],
];

describe('API key authentication', () => {
  it.each(protectedRequests)('rejects %s without an API key', async (_label, makeRequest) => {
    const { api } = buildTestApp();

    const res = await makeRequest(api).expect(401);

    expect(res.body.error).toEqual({
      code: 'UNAUTHORIZED',
      message: 'Missing API key. Provide it in the X-API-Key header.',
    });
    expect(res.body.request_id).toBeTypeOf('string');
  });

  it('rejects an invalid API key without echoing it', async () => {
    const { api } = buildTestApp();
    const wrongKey = 'wrong-secret-key-xyz';

    const res = await api().get('/api/vendors').set('X-API-Key', wrongKey).expect(401);

    expect(res.body.error).toEqual({ code: 'UNAUTHORIZED', message: 'Invalid API key.' });
    expect(JSON.stringify(res.body)).not.toContain(wrongKey);
  });

  it('accepts the configured API key', async () => {
    const { api } = buildTestApp();

    const res = await withAuth(api().get('/api/vendors')).expect(200);

    expect(res.body.meta.count).toBe(5);
  });
});
