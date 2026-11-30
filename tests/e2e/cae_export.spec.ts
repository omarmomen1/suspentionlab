import { test, expect, Page } from '@playwright/test';

/**
 * cae_export.spec.ts (OEM wave 66)
 *
 * Replaces "Feature 4: CAE Exports" of tier1.spec.ts and tier2.spec.ts, which looked for a
 * "Data Export" button and CSV / Adams buttons that do not exist. The real page is /cae, tab
 * "Deck Exporter" (frontend/app/cae/page.tsx): four deck formats, each returning a generated deck
 * with a filename. Needs the Enterprise plan (PlanGate), which the CI seed user james@company.com has.
 */

async function login(page: Page) {
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}

const DECKS: Array<[string, RegExp]> = [
  ['MSC Adams Dataset (.adm)', /\.adm$/i],
  ['MSC Adams Command (.cmd)', /\.cmd$/i],
  ['MSC Adams Python API (.py)', /\.py$/i],
  ['MATLAB / Simulink (.m)', /\.m$/i],
];

test.describe('CAE deck exporter', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/cae');
    await page.getByRole('button', { name: /Deck Exporter/i }).click();
  });

  test('shows the four deck formats and the exported parameter snapshot', async ({ page }) => {
    for (const [label] of DECKS) {
      await expect(page.getByRole('button', { name: new RegExp(label.replace(/[()./]/g, '\\$&')) })).toBeVisible();
    }
    await expect(page.getByText(/Exported Parameters/i)).toBeVisible();
    await expect(page.getByText(/^m_s: /)).toBeVisible();
  });

  for (const [label, ext] of DECKS) {
    test(`generates a non-empty deck for ${label}`, async ({ page }) => {
      await page.getByRole('button', { name: new RegExp(label.replace(/[()./]/g, '\\$&')) }).click();
      const filename = page.locator('span.font-mono.font-bold').filter({ hasText: ext }).first();
      await expect(filename).toBeVisible({ timeout: 30000 });
      const code = page.locator('pre').first();
      await expect(code).toBeVisible();
      expect(((await code.innerText()) || '').trim().length).toBeGreaterThan(50);
      await expect(page.getByRole('alert').filter({ hasText: /export failed/i })).toHaveCount(0);
    });
  }
});
