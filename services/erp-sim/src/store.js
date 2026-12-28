import { createSeedData } from './data/seed.js';
import { AppError } from './errors.js';
import { clone, normalizeKey, normalizeText, sha256 } from './utils.js';

const ACTIVE_PO_STATUSES = new Set(['open', 'partially_billed']);

function computePoStatus(po) {
  if (po.billed_cents <= 0) return 'open';
  if (po.remaining_cents <= 0) return 'closed';
  return 'partially_billed';
}

function withVendorName(record, vendorsById) {
  const vendor = vendorsById.get(record.vendor_id.toUpperCase());
  return { ...clone(record), vendor_name: vendor ? vendor.name : null };
}

function summarizePurchaseOrder(po) {
  return {
    po_number: po.po_number,
    vendor_id: po.vendor_id,
    currency: po.currency,
    status: po.status,
    authorized_total_cents: po.authorized_total_cents,
    billed_cents: po.billed_cents,
    remaining_cents: po.remaining_cents,
  };
}

/**
 * In-memory ERP datastore. State is intentionally ephemeral: restarting the
 * process (or calling reset()) restores the deterministic seed data.
 */
export function createStore({ seed = createSeedData() } = {}) {
  let state;
  const idempotency = new Map();

  function rebuildPurchaseOrderBalances() {
    for (const po of state.purchaseOrders) po.billed_cents = 0;

    const byNumber = new Map(state.purchaseOrders.map((po) => [po.po_number, po]));
    for (const bill of state.bills) {
      const po = byNumber.get(bill.po_number);
      if (!po) {
        throw new Error(`Seed bill ${bill.id} references unknown purchase order ${bill.po_number}.`);
      }
      po.billed_cents += bill.total_cents;
    }

    for (const po of state.purchaseOrders) {
      po.remaining_cents = po.authorized_total_cents - po.billed_cents;
      if (po.remaining_cents < 0) {
        throw new Error(`Seed data over-bills purchase order ${po.po_number}.`);
      }
      po.status = computePoStatus(po);
    }
  }

  function init() {
    const snapshot = clone(seed);

    const purchaseOrders = snapshot.purchaseOrders.map((po) => {
      const lineItems = po.line_items.map((line) => {
        const expected = line.quantity * line.unit_price_cents;
        if (line.amount_cents !== expected) {
          throw new Error(
            `Seed purchase order ${po.po_number} has an inconsistent line amount for line ${line.line_number ?? '?'}.`,
          );
        }
        return { ...line, line_number: line.line_number ?? undefined };
      });
      const subtotal = lineItems.reduce((sum, line) => sum + line.amount_cents, 0);
      const authorized = subtotal + po.estimated_tax_cents;
      return {
        po_number: po.po_number,
        vendor_id: po.vendor_id,
        currency: po.currency,
        issue_date: po.issue_date,
        expected_delivery_date: po.expected_delivery_date,
        notes: po.notes ?? null,
        line_items: lineItems,
        subtotal_cents: subtotal,
        estimated_tax_cents: po.estimated_tax_cents,
        authorized_total_cents: authorized,
        billed_cents: 0,
        remaining_cents: authorized,
        status: 'open',
      };
    });

    const bills = snapshot.bills.map((bill) => ({
      ...bill,
      invoice_number: normalizeText(bill.invoice_number),
      status: bill.status ?? 'posted',
    }));

    const maxBillSequence = bills.reduce((max, bill) => {
      const match = /-(\d+)$/.exec(bill.id);
      return match ? Math.max(max, Number.parseInt(match[1], 10)) : max;
    }, 0);

    state = {
      vendors: snapshot.vendors,
      purchaseOrders,
      bills,
      notifications: [],
      sequence: {
        bill: maxBillSequence + 1,
        notification: 1,
      },
    };

    idempotency.clear();
    rebuildPurchaseOrderBalances();
  }

  init();

  function vendorsById() {
    return new Map(state.vendors.map((vendor) => [vendor.id.toUpperCase(), vendor]));
  }

  function getCounts() {
    return {
      vendors: state.vendors.length,
      purchase_orders: state.purchaseOrders.length,
      bills: state.bills.length,
      notifications: state.notifications.length,
    };
  }

  function reset() {
    init();
    return getCounts();
  }

  function listVendors({ name, tax_id, active } = {}) {
    const nameFilter = normalizeKey(name ?? '');
    const taxFilter = normalizeKey(tax_id ?? '');

    return clone(
      state.vendors
        .filter((vendor) => !nameFilter || normalizeKey(vendor.name).includes(nameFilter))
        .filter((vendor) => !taxFilter || normalizeKey(vendor.tax_id) === taxFilter)
        .filter((vendor) => active === undefined || vendor.active === active)
        .sort((a, b) => a.name.localeCompare(b.name)),
    );
  }

  function getVendor(id) {
    const key = normalizeKey(id);
    const vendor = state.vendors.find((item) => item.id.toUpperCase() === key);
    return vendor ? clone(vendor) : null;
  }

  function listPurchaseOrders({ vendor_id, status } = {}) {
    const vendorFilter = vendor_id ? normalizeKey(vendor_id) : '';
    const vendors = vendorsById();

    return state.purchaseOrders
      .filter((po) => !vendorFilter || po.vendor_id.toUpperCase() === vendorFilter)
      .filter((po) => !status || po.status === status)
      .sort((a, b) => a.po_number.localeCompare(b.po_number))
      .map((po) => withVendorName(po, vendors));
  }

  function getPurchaseOrder(poNumber) {
    const key = normalizeKey(poNumber);
    const po = state.purchaseOrders.find((item) => item.po_number.toUpperCase() === key);
    return po ? withVendorName(po, vendorsById()) : null;
  }

  function listBills({ vendor_id, invoice_number } = {}) {
    const vendorFilter = vendor_id ? normalizeKey(vendor_id) : '';
    const invoiceFilter = invoice_number ? normalizeKey(invoice_number) : '';
    const vendors = vendorsById();

    return state.bills
      .filter((bill) => !vendorFilter || bill.vendor_id.toUpperCase() === vendorFilter)
      .filter((bill) => !invoiceFilter || normalizeKey(bill.invoice_number) === invoiceFilter)
      .sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id))
      .map((bill) => withVendorName(bill, vendors));
  }

  function getBill(id) {
    const key = normalizeKey(id);
    const bill = state.bills.find((item) => item.id.toUpperCase() === key);
    return bill ? withVendorName(bill, vendorsById()) : null;
  }

  function createBill(input, idempotencyKey) {
    const payload = { ...input, source_invoice_id: input.source_invoice_id ?? null };
    const requestHash = sha256(JSON.stringify(payload));

    const existingKey = idempotency.get(idempotencyKey);
    if (existingKey) {
      if (existingKey.requestHash !== requestHash) {
        throw new AppError(
          409,
          'IDEMPOTENCY_KEY_REUSED',
          'This Idempotency-Key was already used with a different request payload.',
        );
      }
      return { ...clone(existingKey.response), idempotent_replay: true };
    }

    const vendor = state.vendors.find((item) => item.id.toUpperCase() === normalizeKey(payload.vendor_id));
    if (!vendor) {
      throw new AppError(422, 'VENDOR_NOT_FOUND', `Vendor ${payload.vendor_id} does not exist in the ERP.`);
    }
    if (!vendor.active) {
      throw new AppError(422, 'VENDOR_INACTIVE', `Vendor ${vendor.id} is inactive and cannot receive new bills.`);
    }

    const po = state.purchaseOrders.find((item) => item.po_number.toUpperCase() === normalizeKey(payload.po_number));
    if (!po) {
      throw new AppError(422, 'PO_NOT_FOUND', `Purchase order ${payload.po_number} does not exist in the ERP.`);
    }
    if (po.vendor_id.toUpperCase() !== vendor.id.toUpperCase()) {
      throw new AppError(
        422,
        'PO_VENDOR_MISMATCH',
        `Purchase order ${po.po_number} belongs to vendor ${po.vendor_id}, not ${vendor.id}.`,
      );
    }
    if (po.currency !== payload.currency) {
      throw new AppError(
        422,
        'CURRENCY_MISMATCH',
        `Purchase order ${po.po_number} is denominated in ${po.currency}, but the bill is in ${payload.currency}.`,
      );
    }

    const invoiceNumber = normalizeText(payload.invoice_number);
    const duplicate = state.bills.find(
      (bill) =>
        bill.vendor_id.toUpperCase() === vendor.id.toUpperCase() &&
        normalizeKey(bill.invoice_number) === normalizeKey(invoiceNumber),
    );
    if (duplicate) {
      throw new AppError(
        409,
        'DUPLICATE_BILL',
        `Invoice ${invoiceNumber} from vendor ${vendor.id} was already posted as bill ${duplicate.id}.`,
        {
          existing_bill_id: duplicate.id,
          invoice_number: duplicate.invoice_number,
          vendor_id: vendor.id,
        },
      );
    }

    if (!ACTIVE_PO_STATUSES.has(po.status)) {
      throw new AppError(409, 'PO_NOT_OPEN', `Purchase order ${po.po_number} is ${po.status} and cannot accept new bills.`);
    }
    if (payload.total_cents > po.remaining_cents) {
      throw new AppError(
        409,
        'PO_REMAINING_EXCEEDED',
        `Bill total (${payload.total_cents} cents) exceeds the remaining amount on ${po.po_number} (${po.remaining_cents} cents).`,
        {
          po_number: po.po_number,
          remaining_cents: po.remaining_cents,
          total_cents: payload.total_cents,
        },
      );
    }

    const mismatches = [];
    payload.line_items.forEach((line, index) => {
      const expected = line.quantity * line.unit_price_cents;
      if (line.amount_cents !== expected) {
        mismatches.push({
          field: `line_items[${index}].amount_cents`,
          expected_cents: expected,
          actual_cents: line.amount_cents,
        });
      }
    });
    const lineSum = payload.line_items.reduce((sum, line) => sum + line.amount_cents, 0);
    if (lineSum !== payload.subtotal_cents) {
      mismatches.push({ field: 'subtotal_cents', expected_cents: lineSum, actual_cents: payload.subtotal_cents });
    }
    const expectedTotal = payload.subtotal_cents + payload.tax_cents;
    if (expectedTotal !== payload.total_cents) {
      mismatches.push({ field: 'total_cents', expected_cents: expectedTotal, actual_cents: payload.total_cents });
    }
    if (mismatches.length > 0) {
      throw new AppError(
        422,
        'INVOICE_TOTALS_MISMATCH',
        'The bill totals are internally inconsistent. The ERP rejected the bill.',
        { mismatches },
      );
    }

    if (payload.due_date < payload.invoice_date) {
      throw new AppError(422, 'INVALID_DUE_DATE', 'due_date must be on or after invoice_date.');
    }

    const now = new Date().toISOString();
    const year = now.slice(0, 4);
    const sequence = state.sequence.bill;
    state.sequence.bill += 1;

    const bill = {
      id: `BILL-${year}-${String(sequence).padStart(4, '0')}`,
      vendor_id: vendor.id,
      invoice_number: invoiceNumber,
      invoice_date: payload.invoice_date,
      due_date: payload.due_date,
      currency: payload.currency,
      po_number: po.po_number,
      line_items: payload.line_items.map((line) => ({
        description: line.description,
        quantity: line.quantity,
        unit_price_cents: line.unit_price_cents,
        amount_cents: line.amount_cents,
      })),
      subtotal_cents: payload.subtotal_cents,
      tax_cents: payload.tax_cents,
      total_cents: payload.total_cents,
      status: 'posted',
      source_invoice_id: payload.source_invoice_id,
      created_at: now,
    };

    state.bills.push(bill);
    po.billed_cents += bill.total_cents;
    po.remaining_cents = po.authorized_total_cents - po.billed_cents;
    po.status = computePoStatus(po);

    const response = {
      bill: withVendorName(bill, vendorsById()),
      purchase_order: summarizePurchaseOrder(po),
    };
    idempotency.set(idempotencyKey, { requestHash, response: clone(response) });
    return { ...response, idempotent_replay: false };
  }

  function createNotification(input) {
    const notification = {
      id: `NTF-${String(state.sequence.notification).padStart(4, '0')}`,
      type: input.type ?? 'INFO',
      invoice_id: input.invoice_id ?? null,
      recipient: input.recipient ?? 'ap-team',
      subject: input.subject,
      message: input.message,
      metadata: input.metadata ?? {},
      created_at: new Date().toISOString(),
    };
    state.sequence.notification += 1;
    state.notifications.push(notification);
    return clone(notification);
  }

  function listNotifications({ limit = 50, type } = {}) {
    return clone(
      state.notifications
        .filter((notification) => !type || notification.type === type)
        .slice()
        .reverse()
        .slice(0, limit),
    );
  }

  return {
    reset,
    getCounts,
    listVendors,
    getVendor,
    listPurchaseOrders,
    getPurchaseOrder,
    listBills,
    getBill,
    createBill,
    createNotification,
    listNotifications,
  };
}
