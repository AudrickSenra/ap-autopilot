import { test, expect } from '@playwright/test';

test.describe('Screenshots para documentação', () => {
  test('dashboard - KPI cards', async ({ page }) => {
    await page.goto('http://localhost:3000/');
    await page.waitForLoadState('networkidle');
    await page.screenshot({ path: 'C:/Users/W/portfolio/ap-autopilot/docs/screenshots/dashboard-kpis.png', fullPage: true });
  });

  test('invoices - review queue', async ({ page }) => {
    await page.goto('http://localhost:3000/invoices');
    await page.waitForLoadState('networkidle');
    await page.screenshot({ path: 'C:/Users/W/portfolio/ap-autopilot/docs/screenshots/invoice-queue.png', fullPage: true });
  });

  test('invoice detail - full view', async ({ page }) => {
    await page.goto('http://localhost:3000/invoices/00000000-0000-0000-0000-000000000000');
    await page.waitForLoadState('networkidle');
    await page.screenshot({ path: 'C:/Users/W/portfolio/ap-autopilot/docs/screenshots/invoice-detail.png', fullPage: true });
  });
});
