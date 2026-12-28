import { createHash } from 'node:crypto';

/**
 * Normalizes identifiers and invoice numbers for case-insensitive comparisons.
 */
export function normalizeKey(value) {
  return String(value ?? '')
    .trim()
    .replace(/\s+/g, ' ')
    .toUpperCase();
}

/**
 * Trims and collapses internal whitespace while preserving the original casing.
 */
export function normalizeText(value) {
  return String(value ?? '')
    .trim()
    .replace(/\s+/g, ' ');
}

export function sha256(value) {
  return createHash('sha256').update(value).digest('hex');
}

export function clone(value) {
  return structuredClone(value);
}

export function isRealIsoDate(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, month, day] = value.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  );
}
