import { randomUUID } from 'node:crypto';

const REQUEST_ID_PATTERN = /^[A-Za-z0-9._-]{1,64}$/;

function resolveRequestId(incoming) {
  if (typeof incoming === 'string' && REQUEST_ID_PATTERN.test(incoming)) return incoming;
  return randomUUID();
}

/**
 * Adds a request id to every request/response and emits one structured log
 * line per completed request. Bodies and headers are never logged.
 */
export function requestContext({ logger }) {
  return function requestContextMiddleware(req, res, next) {
    const requestId = resolveRequestId(req.get('x-request-id'));
    req.id = requestId;
    res.setHeader('x-request-id', requestId);

    const startedAt = process.hrtime.bigint();

    res.on('finish', () => {
      const durationMs = Number(process.hrtime.bigint() - startedAt) / 1e6;
      const entry = {
        request_id: requestId,
        method: req.method,
        path: req.originalUrl.split('?')[0],
        status: res.statusCode,
        duration_ms: Math.round(durationMs * 100) / 100,
      };

      if (res.statusCode >= 500) logger.error(entry, 'request failed');
      else if (res.statusCode >= 400) logger.warn(entry, 'request completed with client error');
      else logger.info(entry, 'request completed');
    });

    next();
  };
}
