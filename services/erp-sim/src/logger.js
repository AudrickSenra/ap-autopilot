import pino from 'pino';
import { SERVICE_NAME } from './config.js';

export function createLogger({ level = 'info' } = {}) {
  return pino({
    level,
    base: { service: SERVICE_NAME },
    timestamp: pino.stdTimeFunctions.isoTime,
    formatters: {
      level: (label) => ({ level: label }),
    },
    redact: {
      paths: ['req.headers.x-api-key', 'req.headers.authorization', 'headers.x-api-key', 'apiKey'],
      censor: '[REDACTED]',
    },
  });
}
