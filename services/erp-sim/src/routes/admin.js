import { Router } from 'express';
import { AppError } from '../errors.js';

export function createAdminRouter({ store, config }) {
  const router = Router();

  router.post('/reset', (_req, res) => {
    if (!config.allowReset) {
      throw new AppError(
        403,
        'RESET_DISABLED',
        'State reset is disabled. Set ALLOW_RESET=true only for local demos and tests.',
      );
    }
    const counts = store.reset();
    res.json({ data: { reset: true, counts } });
  });

  return router;
}
