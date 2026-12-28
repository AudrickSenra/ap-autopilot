import { describe, expect, it } from 'vitest';
import { buildTestApp } from './helpers.js';

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

describe('health, request context and routing', () => {
  it('exposes an unauthenticated health endpoint', async () => {
    const { api } = buildTestApp();

    const res = await api().get('/health').expect(200);

    expect(res.body).toMatchObject({ status: 'ok', service: 'erp-sim', version: '0.1.0-test' });
    expect(res.body.uptime_seconds).toBeTypeOf('number');
    expect(Number.isNaN(Date.parse(res.body.timestamp))).toBe(false);
    expect(res.headers['x-request-id']).toMatch(UUID_PATTERN);
  });

  it('echoes a valid incoming x-request-id', async () => {
    const { api } = buildTestApp();

    const res = await api().get('/health').set('X-Request-Id', 'demo-request-123').expect(200);

    expect(res.headers['x-request-id']).toBe('demo-request-123');
  });

  it('replaces an unsafe incoming x-request-id', async () => {
    const { api } = buildTestApp();

    const res = await api().get('/health').set('X-Request-Id', 'bad id <script>').expect(200);

    expect(res.headers['x-request-id']).not.toBe('bad id <script>');
    expect(res.headers['x-request-id']).toMatch(UUID_PATTERN);
  });

  it('returns a JSON 404 envelope for unknown routes', async () => {
    const { api } = buildTestApp();

    const res = await api().get('/does-not-exist').expect(404);

    expect(res.body).toEqual({
      error: { code: 'ROUTE_NOT_FOUND', message: 'Route GET /does-not-exist was not found.' },
      request_id: res.headers['x-request-id'],
    });
  });
});
