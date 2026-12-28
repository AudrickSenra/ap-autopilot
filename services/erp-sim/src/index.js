import { createApp } from './app.js';
import { loadConfig, loadEnvironment } from './config.js';
import { createLogger } from './logger.js';

loadEnvironment();

let config;
try {
  config = loadConfig();
} catch (error) {
  console.error(`[erp-sim] configuration error: ${error.message}`);
  process.exit(1);
}

const logger = createLogger({ level: config.logLevel });
const app = createApp({ config, logger });

const server = app.listen(config.port, () => {
  logger.info(
    {
      port: config.port,
      env: process.env.APP_ENV ?? 'development',
      allow_reset: config.allowReset,
    },
    'ERP simulator listening',
  );
});

let shuttingDown = false;

function shutdown(signal) {
  if (shuttingDown) return;
  shuttingDown = true;
  logger.info({ signal }, 'shutdown requested');

  server.close((error) => {
    if (error) {
      logger.error({ err: error }, 'error while closing HTTP server');
      process.exit(1);
    }
    process.exit(0);
  });

  setTimeout(() => {
    logger.error('forced shutdown after timeout');
    process.exit(1);
  }, 5000).unref();
}

process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
