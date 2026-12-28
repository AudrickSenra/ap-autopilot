import { Router } from 'express';
import { AppError } from '../errors.js';
import { createBillSchema, listBillsQuerySchema } from '../schemas.js';

const IDEMPOTENCY_KEY_PATTERN = /^[A-Za-z0-9._:-]{1,128}$/;

export function createBillsRouter({ store }) {
  const router = Router();

  router.get('/', (req, res) => {
    const query = listBillsQuerySchema.parse(req.query);
    const bills = store.listBills({
      vendor_id: query.vendor_id || undefined,
      invoice_number: query.invoice_number || undefined,
    });
    res.json({ data: bills, meta: { count: bills.length } });
  });

  router.get('/:billId', (req, res) => {
    const bill = store.getBill(req.params.billId);
    if (!bill) {
      throw new AppError(404, 'BILL_NOT_FOUND', `Bill ${req.params.billId} was not found.`);
    }
    res.json({ data: bill });
  });

  router.post('/', (req, res) => {
    const idempotencyKey = req.get('idempotency-key');
    if (!idempotencyKey) {
      throw new AppError(
        400,
        'IDEMPOTENCY_KEY_REQUIRED',
        'The Idempotency-Key header is required for POST /api/bills.',
      );
    }
    if (!IDEMPOTENCY_KEY_PATTERN.test(idempotencyKey)) {
      throw new AppError(
        400,
        'INVALID_IDEMPOTENCY_KEY',
        'Idempotency-Key must be 1-128 characters long and contain only letters, digits, ".", "_", ":" or "-".',
      );
    }

    const payload = createBillSchema.parse(req.body ?? {});
    const result = store.createBill(payload, idempotencyKey);

    res.status(result.idempotent_replay ? 200 : 201).json({
      data: {
        bill: result.bill,
        purchase_order: result.purchase_order,
      },
      meta: { idempotent_replay: result.idempotent_replay },
    });
  });

  return router;
}
