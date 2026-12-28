import { beforeEach, describe, expect, it } from 'vitest';
import { buildTestApp, withAuth } from './helpers.js';

async function createNotification(api, body) {
  return withAuth(api().post('/api/notifications')).send(body).expect(201);
}

describe('notifications outbox API', () => {
  let api;

  beforeEach(() => {
    ({ api } = buildTestApp());
  });

  it('creates a notification with default fields', async () => {
    const res = await createNotification(api, {
      subject: 'Invoice needs review',
      message: 'Invoice inv-demo-0001 requires human review.',
    });

    expect(res.body.data).toMatchObject({
      id: 'NTF-0001',
      type: 'INFO',
      invoice_id: null,
      recipient: 'ap-team',
      subject: 'Invoice needs review',
      message: 'Invoice inv-demo-0001 requires human review.',
      metadata: {},
    });
    expect(Number.isNaN(Date.parse(res.body.data.created_at))).toBe(false);
  });

  it('stores custom notification fields', async () => {
    const res = await createNotification(api, {
      type: 'WARNING',
      invoice_id: 'inv-demo-0002',
      recipient: 'finance-ops@demo.example',
      subject: 'PO mismatch',
      message: 'Bill total exceeds the remaining purchase order amount.',
      metadata: { po_number: 'PO-2026-1004', remaining_cents: 155520 },
    });

    expect(res.body.data).toMatchObject({
      id: 'NTF-0001',
      type: 'WARNING',
      invoice_id: 'inv-demo-0002',
      recipient: 'finance-ops@demo.example',
      subject: 'PO mismatch',
      metadata: { po_number: 'PO-2026-1004', remaining_cents: 155520 },
    });
  });

  it('lists notifications newest first and supports limit and type filters', async () => {
    await createNotification(api, { subject: 'First', message: 'First notification.' });
    await createNotification(api, { type: 'ERROR', subject: 'Second', message: 'Second notification.' });
    await createNotification(api, { subject: 'Third', message: 'Third notification.' });

    const all = await withAuth(api().get('/api/notifications')).expect(200);
    expect(all.body.meta).toEqual({ count: 3 });
    expect(all.body.data.map((item) => item.id)).toEqual(['NTF-0003', 'NTF-0002', 'NTF-0001']);

    const limited = await withAuth(api().get('/api/notifications').query({ limit: 2 })).expect(200);
    expect(limited.body.meta).toEqual({ count: 2 });
    expect(limited.body.data.map((item) => item.id)).toEqual(['NTF-0003', 'NTF-0002']);

    const errors = await withAuth(api().get('/api/notifications').query({ type: 'ERROR' })).expect(200);
    expect(errors.body.meta).toEqual({ count: 1 });
    expect(errors.body.data[0].id).toBe('NTF-0002');

    const info = await withAuth(api().get('/api/notifications').query({ type: 'INFO' })).expect(200);
    expect(info.body.meta).toEqual({ count: 2 });
  });

  it('rejects invalid notification payloads', async () => {
    const missingFields = await withAuth(api().post('/api/notifications')).send({ subject: 'Only subject' }).expect(422);
    expect(missingFields.body.error.code).toBe('VALIDATION_ERROR');
    expect(missingFields.body.error.details).toEqual(
      expect.arrayContaining([expect.objectContaining({ path: 'message' })]),
    );

    const emptySubject = await withAuth(api().post('/api/notifications'))
      .send({ subject: '   ', message: 'Body' })
      .expect(422);
    expect(emptySubject.body.error.code).toBe('VALIDATION_ERROR');

    const invalidType = await withAuth(api().post('/api/notifications'))
      .send({ type: 'DEBUG', subject: 'Subject', message: 'Body' })
      .expect(422);
    expect(invalidType.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('rejects invalid list query parameters', async () => {
    for (const query of ['limit=0', 'limit=201', 'limit=abc', 'type=DEBUG']) {
      const res = await withAuth(api().get(`/api/notifications?${query}`)).expect(422);
      expect(res.body.error.code, query).toBe('VALIDATION_ERROR');
    }
  });
});
