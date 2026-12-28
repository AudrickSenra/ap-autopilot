import { Router } from 'express';
import { AppError } from '../errors.js';
import { listPurchaseOrdersQuerySchema } from '../schemas.js';

export function createPurchaseOrdersRouter({ store }) {
  const router = Router();

  router.get('/', (req, res) => {
    const query = listPurchaseOrdersQuerySchema.parse(req.query);
    const purchaseOrders = store.listPurchaseOrders({
      vendor_id: query.vendor_id || undefined,
      status: query.status || undefined,
    });
    res.json({ data: purchaseOrders, meta: { count: purchaseOrders.length } });
  });

  router.get('/:poNumber', (req, res) => {
    const purchaseOrder = store.getPurchaseOrder(req.params.poNumber);
    if (!purchaseOrder) {
      throw new AppError(404, 'PO_NOT_FOUND', `Purchase order ${req.params.poNumber} was not found.`);
    }
    res.json({ data: purchaseOrder });
  });

  return router;
}
