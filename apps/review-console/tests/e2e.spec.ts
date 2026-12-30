/**
 * Review Console end-to-end tests.
 *
 * These tests run against the full AP Autopilot stack (Docker Compose).
 * They require the Agent API to be running on localhost:8000 and the
 * Review Console dev server on localhost:5173.
 *
 * Run with: npx playwright test
 * (Ensure docker compose is up and the console dev server is running.)
 */

import { test, expect } from '@playwright/test';

test.describe('Review Console E2E', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('dashboard loads and shows KPI cards', async ({ page }) => {
    await expect(page.locator('h1')).toContainText('Dashboard');
    const count = await page.locator('.kpi-card').count();
    expect(count).toBeGreaterThan(0);
  });

  test('navigates to invoices page', async ({ page }) => {
    await page.click('a[href="/invoices"]');
    await expect(page.locator('h1')).toContainText('Invoices');
  });

  test('shows empty state when no invoices', async ({ page }) => {
    await page.click('a[href="/invoices"]');
    await expect(page.getByText('No invoices found.')).toBeVisible();
  });

  test('invoice detail page renders', async ({ page }) => {
    // Navigate directly to a non-existent invoice to verify error handling
    await page.goto('/invoices/00000000-0000-0000-0000-000000000000');
    // Should show an error message or the invoice detail if it exists
    await expect(
      page.locator('.error-banner, h1').first()
    ).toBeVisible();
  });
});
