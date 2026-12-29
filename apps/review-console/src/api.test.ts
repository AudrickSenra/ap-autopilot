import { describe, expect, it, vi } from 'vitest';
import { api } from './api';

describe('api client', () => {
  it('attaches console token to requests', async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify({ data: [] }), { status: 200 }))
    );
    vi.stubGlobal('fetch', fetchMock);

    api.setConsoleToken('test-token');
    await api.listInvoices();

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/invoices',
      expect.objectContaining({
        headers: expect.objectContaining({ 'X-Console-Token': 'test-token' }),
      })
    );
  });

  it('throws on non-ok responses', async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({ error: { code: 'VALIDATION_ERROR', message: 'bad' } }),
          { status: 422 }
        )
      )
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(api.getInvoice('abc')).rejects.toThrow('bad');
  });
});
