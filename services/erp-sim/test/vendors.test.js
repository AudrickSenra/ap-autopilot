import { beforeEach, describe, expect, it } from 'vitest';
import { buildTestApp, withAuth } from './helpers.js';

describe('vendors API', () => {
  let api;

  beforeEach(() => {
    ({ api } = buildTestApp());
  });

  it('lists all seeded vendors sorted by name', async () => {
    const res = await withAuth(api().get('/api/vendors')).expect(200);

    expect(res.body.meta).toEqual({ count: 5 });
    expect(res.body.data.map((vendor) => vendor.name)).toEqual([
      'Acme Cloud Services Inc.',
      'Blue Harbor Logistics Ltd.',
      'Cascade Print Co.',
      'Northwind Office Supplies LLC',
      'Summit Ridge Components LLC',
    ]);
    expect(res.body.data[0]).toMatchObject({
      id: 'V-1002',
      tax_id: 'DEMO-TX-1002',
      active: true,
      payment_terms: 'NET30',
      currency: 'USD',
    });
  });

  it('filters vendors by partial name (case-insensitive)', async () => {
    const res = await withAuth(api().get('/api/vendors').query({ name: 'logistics' })).expect(200);

    expect(res.body.meta.count).toBe(1);
    expect(res.body.data[0].id).toBe('V-1003');
  });

  it('filters vendors by tax id (case-insensitive)', async () => {
    const res = await withAuth(api().get('/api/vendors').query({ tax_id: 'demo-tx-1002' })).expect(200);

    expect(res.body.meta.count).toBe(1);
    expect(res.body.data[0].name).toBe('Acme Cloud Services Inc.');
  });

  it('filters vendors by active flag', async () => {
    const active = await withAuth(api().get('/api/vendors').query({ active: 'true' })).expect(200);
    const inactive = await withAuth(api().get('/api/vendors').query({ active: 'false' })).expect(200);

    expect(active.body.meta.count).toBe(4);
    expect(active.body.data.every((vendor) => vendor.active === true)).toBe(true);
    expect(inactive.body.meta.count).toBe(1);
    expect(inactive.body.data[0].id).toBe('V-1005');
  });

  it('combines filters', async () => {
    const res = await withAuth(api().get('/api/vendors').query({ name: 'acme', active: 'true' })).expect(200);

    expect(res.body.meta.count).toBe(1);
    expect(res.body.data[0].id).toBe('V-1002');
  });

  it('returns a single vendor by id (case-insensitive)', async () => {
    const res = await withAuth(api().get('/api/vendors/v-1001')).expect(200);

    expect(res.body.data).toMatchObject({
      id: 'V-1001',
      name: 'Northwind Office Supplies LLC',
      email: 'billing@northwind-office.example',
      payment_terms: 'NET30',
    });
  });

  it('returns 404 for an unknown vendor', async () => {
    const res = await withAuth(api().get('/api/vendors/V-9999')).expect(404);

    expect(res.body.error).toMatchObject({ code: 'VENDOR_NOT_FOUND' });
    expect(res.body.error.message).toContain('V-9999');
  });

  it('rejects invalid query parameters', async () => {
    const res = await withAuth(api().get('/api/vendors?active=maybe')).expect(422);

    expect(res.body.error.code).toBe('VALIDATION_ERROR');
    expect(res.body.error.details).toEqual(
      expect.arrayContaining([expect.objectContaining({ path: 'active' })]),
    );
  });
});
