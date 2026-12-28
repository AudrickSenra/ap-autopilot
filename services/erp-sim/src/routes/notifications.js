import { Router } from 'express';
import { createNotificationSchema, listNotificationsQuerySchema } from '../schemas.js';

export function createNotificationsRouter({ store }) {
  const router = Router();

  router.get('/', (req, res) => {
    const query = listNotificationsQuerySchema.parse(req.query);
    const notifications = store.listNotifications({ limit: query.limit, type: query.type });
    res.json({ data: notifications, meta: { count: notifications.length } });
  });

  router.post('/', (req, res) => {
    const payload = createNotificationSchema.parse(req.body ?? {});
    const notification = store.createNotification(payload);
    res.status(201).json({ data: notification });
  });

  return router;
}
