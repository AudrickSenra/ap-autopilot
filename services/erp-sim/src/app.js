import express from 'express';
import { apiKeyAuth } from './middleware/auth.js';
import { errorHandler, notFoundHandler } from './middleware/errorHandler.js';
import { requestContext } from './middleware/requestContext.js';
import { createAdminRouter } from './routes/admin.js';
import { createBillsRouter } from './routes/bills.js';
import { createHealthRouter } from './routes/health.js';
import { createNotificationsRouter } from './routes/notifications.js';
import { createPurchaseOrdersRouter } from './routes/purchaseOrders.js';
import { createVendorsRouter } from './routes/vendors.js';
import { createStore } from './store.js';

/**
 * Builds the Express application without binding a port, which keeps the app
 * easy to exercise through Supertest in the test suite.
 */
export function createApp({ config, logger, store = createStore() }) {
  const app = express();
  app.disable('x-powered-by');

  app.use(requestContext({ logger }));
  app.use(express.json({ limit: '100kb' }));

  app.use(createHealthRouter({ config }));

  const api = express.Router();
  api.use(apiKeyAuth({ apiKey: config.apiKey }));
  api.use('/vendors', createVendorsRouter({ store }));
  api.use('/purchase-orders', createPurchaseOrdersRouter({ store }));
  api.use('/bills', createBillsRouter({ store }));
  api.use('/notifications', createNotificationsRouter({ store }));
  api.use('/admin', createAdminRouter({ store, config }));

  app.use('/api', api);
  app.use(notFoundHandler);
  app.use(errorHandler({ logger }));

  return app;
}
