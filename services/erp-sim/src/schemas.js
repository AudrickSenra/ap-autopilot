import { z } from 'zod';
import { isRealIsoDate } from './utils.js';

const isoDate = z.string().refine((value) => isRealIsoDate(value), {
  message: 'Expected a valid date in YYYY-MM-DD format.',
});

const moneyCents = z.number().int().min(0).max(9_999_999_999);

const MAX_LINE_ITEMS = 100;

export const billLineItemSchema = z.object({
  description: z.string().trim().min(1).max(300),
  quantity: z.number().int().min(1).max(1_000_000),
  unit_price_cents: moneyCents,
  amount_cents: moneyCents,
});

export const createBillSchema = z.object({
  vendor_id: z.string().trim().min(1).max(64),
  invoice_number: z.string().trim().min(1).max(64),
  invoice_date: isoDate,
  due_date: isoDate,
  currency: z.enum(['USD', 'EUR', 'GBP']),
  po_number: z.string().trim().min(1).max(64),
  line_items: z.array(billLineItemSchema).min(1).max(MAX_LINE_ITEMS),
  subtotal_cents: moneyCents,
  tax_cents: moneyCents,
  total_cents: moneyCents,
  source_invoice_id: z.string().trim().min(1).max(128).nullable().optional(),
});

export const createNotificationSchema = z.object({
  type: z.enum(['INFO', 'SUCCESS', 'WARNING', 'ERROR']).optional(),
  invoice_id: z.string().trim().min(1).max(128).nullable().optional(),
  recipient: z.string().trim().min(1).max(120).optional(),
  subject: z.string().trim().min(1).max(200),
  message: z.string().trim().min(1).max(2000),
  metadata: z.record(z.string(), z.unknown()).optional(),
});

const optionalQueryString = (max = 100) => z.string().trim().max(max).optional();

export const listVendorsQuerySchema = z.object({
  name: optionalQueryString(120),
  tax_id: optionalQueryString(64),
  active: z.enum(['true', 'false']).optional(),
});

export const listPurchaseOrdersQuerySchema = z.object({
  vendor_id: optionalQueryString(64),
  status: z.enum(['open', 'partially_billed', 'closed']).optional(),
});

export const listBillsQuerySchema = z.object({
  vendor_id: optionalQueryString(64),
  invoice_number: optionalQueryString(64),
});

export const listNotificationsQuerySchema = z.object({
  limit: z.coerce.number().int().min(1).max(200).default(50),
  type: z.enum(['INFO', 'SUCCESS', 'WARNING', 'ERROR']).optional(),
});
