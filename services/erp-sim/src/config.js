import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseEnv } from 'node:util';

export const SERVICE_NAME = 'erp-sim';
export const SERVICE_VERSION = '0.1.0';

const currentDir = path.dirname(fileURLToPath(import.meta.url));
const ROOT_ENV_PATH = path.resolve(currentDir, '../../../.env');

/**
 * Load the repository-root `.env` file when present.
 * Variables already defined in the real environment take precedence.
 */
export function loadEnvironment(envPath = ROOT_ENV_PATH) {
  let content;
  try {
    content = readFileSync(envPath, 'utf8');
  } catch (error) {
    if (error?.code === 'ENOENT') return;
    throw error;
  }

  const parsed = parseEnv(content);
  for (const [key, value] of Object.entries(parsed)) {
    if (process.env[key] === undefined) process.env[key] = value;
  }
}

function parseBoolean(value, fallback = false) {
  if (value === undefined || value === '') return fallback;
  return ['1', 'true', 'yes', 'on'].includes(String(value).trim().toLowerCase());
}

export function loadConfig(env = process.env) {
  const rawPort = String(env.ERP_SIM_PORT ?? '4000').trim();
  const port = Number(rawPort);
  if (!/^\d+$/.test(rawPort) || !Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('ERP_SIM_PORT must be an integer between 1 and 65535.');
  }

  const apiKey = (env.ERP_API_KEY ?? '').trim();
  if (!apiKey) {
    throw new Error('ERP_API_KEY is required. Set it in the environment or in the repository-root .env file.');
  }
  if (apiKey.length < 8) {
    throw new Error('ERP_API_KEY must be at least 8 characters long.');
  }

  return {
    serviceName: SERVICE_NAME,
    version: SERVICE_VERSION,
    port,
    apiKey,
    allowReset: parseBoolean(env.ALLOW_RESET, false),
    logLevel: (env.LOG_LEVEL ?? 'info').trim() || 'info',
  };
}
