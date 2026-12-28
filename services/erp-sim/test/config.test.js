import { describe, expect, it } from 'vitest';
import { loadConfig } from '../src/config.js';

const validKey = 'test-api-key-1234567890';

describe('loadConfig', () => {
  it('parses a valid environment', () => {
    const config = loadConfig({
      ERP_API_KEY: validKey,
      ERP_SIM_PORT: '4100',
      ALLOW_RESET: 'true',
      LOG_LEVEL: 'debug',
    });

    expect(config).toEqual({
      serviceName: 'erp-sim',
      version: '0.1.0',
      port: 4100,
      apiKey: validKey,
      allowReset: true,
      logLevel: 'debug',
    });
  });

  it('applies safe defaults', () => {
    const config = loadConfig({ ERP_API_KEY: validKey });

    expect(config.port).toBe(4000);
    expect(config.allowReset).toBe(false);
    expect(config.logLevel).toBe('info');
  });

  it.each(['0', '65536', 'abc', '4000.5', ''])('rejects invalid ERP_SIM_PORT value %j', (port) => {
    expect(() => loadConfig({ ERP_API_KEY: validKey, ERP_SIM_PORT: port })).toThrow(/ERP_SIM_PORT/);
  });

  it('requires ERP_API_KEY', () => {
    expect(() => loadConfig({})).toThrow(/ERP_API_KEY is required/);
    expect(() => loadConfig({ ERP_API_KEY: '   ' })).toThrow(/ERP_API_KEY is required/);
  });

  it('rejects short API keys', () => {
    expect(() => loadConfig({ ERP_API_KEY: 'short' })).toThrow(/at least 8 characters/);
  });

  it('accepts truthy variants for ALLOW_RESET', () => {
    for (const value of ['1', 'true', 'TRUE', 'yes', 'on']) {
      expect(loadConfig({ ERP_API_KEY: validKey, ALLOW_RESET: value }).allowReset).toBe(true);
    }
    for (const value of ['0', 'false', 'no', 'off', 'maybe']) {
      expect(loadConfig({ ERP_API_KEY: validKey, ALLOW_RESET: value }).allowReset).toBe(false);
    }
  });
});
