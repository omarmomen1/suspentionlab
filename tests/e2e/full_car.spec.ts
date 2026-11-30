import { test, expect, Page } from '@playwright/test';

/**
 * full_car.spec.ts (OEM wave 66)
 *
 * Replaces "Feature 2: Full Car Simulation" of tier1.spec.ts (it waited for "Run Full Car
 * Simulation", "Front Stiffness", test ids the page never had). Selectors read from
 * frontend/app/full-car/page.tsx: #btn-run, #full-car-preset-select, #sim-report and the
 * empty-state prompt "Configure parameters and click Run Solver". No live account.
 */

async function login(page: Page) {
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}

test.describe('Full car', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/full-car');
  });

  test('page renders with Run Solver and the empty-state prompt', async ({ page }) => {
    await expect(page.getByRole('heading', { level: 1, name: /Full Car/i })).toBeVisible();
    await expect(page.locator('#btn-run')).toBeVisible();
    await expect(page.getByText(/Configure parameters and click/i)).toBeVisible();
    await expect(page.locator('#sim-report')).toHaveCount(0);
  });

  test('parameter reset and undo controls are present', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Reset parameters to defaults' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Undo parameter change' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Redo parameter change' })).toBeVisible();
  });

  test('runs the solver with default parameters and shows the report', async ({ page }) => {
    test.setTimeout(120000);
    await page.locator('#btn-run').click();
    await expect(page.locator('#sim-report')).toBeVisible({ timeout: 90000 });
    await expect(page.getByRole('tablist', { name: /Full-car simulation views/i })).toBeVisible();
  });
});
