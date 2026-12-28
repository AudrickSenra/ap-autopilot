import { createHash, timingSafeEqual } from 'node:crypto';
import { AppError } from '../errors.js';

function digest(value) {
  return createHash('sha256').update(value, 'utf8').digest();
}

/**
 * Protects /api/* with a shared API key sent in the X-API-Key header.
 * Digests are compared with timingSafeEqual to avoid timing side channels.
 */
export function apiKeyAuth({ apiKey }) {
  const expected = digest(apiKey);

  return function apiKeyAuthMiddleware(req, _res, next) {
    const provided = req.get('x-api-key');
    if (!provided) {
      next(new AppError(401, 'UNAUTHORIZED', 'Missing API key. Provide it in the X-API-Key header.'));
      return;
    }

    if (!timingSafeEqual(expected, digest(provided))) {
      next(new AppError(401, 'UNAUTHORIZED', 'Invalid API key.'));
      return;
    }

    next();
  };
}
