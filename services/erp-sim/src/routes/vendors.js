import { Router } from 'express';
import { AppError } from '../errors.js';
import { listVendorsQuerySchema } from '../schemas.js';

export function createVendorsRouter({ store }) {
  const router = Router();

  router.get('/', (req, res) => {
    const query = listVendorsQuerySchema.parse(req.query);
    const vendors = store.listVendors({
      name: query.name || undefined,
      tax_id: query.tax_id || undefined,
      active: query.active === undefined ? undefined : query.active === 'true',
    });
    res.json({ data: vendors, meta: { count: vendors.length } });
  });

  router.get('/:vendorId', (req, res) => {
    const vendor = store.getVendor(req.params.vendorId);
    if (!vendor) {
      throw new AppError(404, 'VENDOR_NOT_FOUND', `Vendor ${req.params.vendorId} was not found.`);
    }
    res.json({ data: vendor });
  });

  return router;
}
