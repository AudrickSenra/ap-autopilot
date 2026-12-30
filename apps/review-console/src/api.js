/* Review Console — API client for the Agent API.
 * All calls go through /api which the dev proxy (and nginx in Docker)
 * forwards to the Agent API. The console token is attached to requests
 * that require it.
 */

const BASE = '/api/v1';

let consoleToken = null;

export function setConsoleToken(token) {
  consoleToken = token;
}

// Default console token for local demo environment
if (!consoleToken) {
  consoleToken = 'dev-only-console-token-change-me';
}

async function request(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  if (consoleToken) {
    headers['X-Console-Token'] = consoleToken;
  }

  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error?.message || `Request failed (${res.status})`);
  }

  return res.json();
}

export const api = {
  setConsoleToken: (token) => {
    consoleToken = token;
  },
  listInvoices: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request(`/invoices${qs ? `?${qs}` : ''}`);
  },
  getInvoice: (id) => request(`/invoices/${id}`),
  recordDecision: (id, body) =>
    request(`/invoices/${id}/decision`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getMetrics: () => request('/metrics/summary'),
};
