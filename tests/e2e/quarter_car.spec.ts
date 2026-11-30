import { test, expect, Page } from '@playwright/test';

/**
 * quarter_car.spec.ts (OEM wave 66)
 *
 * Replaces the "Feature 1: Quarter Car Simulation" block of tier1.spec.ts, which waited for
 * labels, buttons and test ids the app never had ("Run Simulation", "Sprung Mass" matching two
 * elements, results-chart, sim-history). Every selector below was taken from
 * frontend/app/quarter-car/page.tsx and components/sim/ParameterControls.tsx:
 *   #btn-run, #sprung-mass (ParameterInput id = slug of its label), #qcar-road-profile,
 *   #sim-report.
 * Uses the same sign-in as smoke.spec.ts (enterprise admin seeded by CI). No live account.
 */

async function login(page: Page) {
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}

test.describe('Quarter car', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.goto('/quarter-car');
  });

  test('page renders with the Run Solver button and road profile selector', async ({ page }) => {
    await expect(page.getByRole('heading', { level: 1, name: /Quarter Car/i })).toBeVisible();
    await expect(page.locator('#btn-run')).toBeVisible();
    await expect(page.locator('#qcar-road-profile')).toBeVisible();
  });

  test('clamps a non-positive sprung mass to the minimum (1 kg) instead of accepting it', async ({ page }) => {
    // ParameterInput commits on Enter/blur and clamps to its min (Sprung Mass min = 1), so the
    // solver never receives a negative mass. CI run 46419361173 showed the old "error banner"
    // expectation was wrong about the UI: no banner appears because the value never goes negative.
    const mass = page.locator('#sprung-mass');
    await mass.fill('-10');
    await mass.press('Enter');
    await expect(mass).toHaveValue('1');
    await expect(page.getByTestId('qcar-param-error')).toHaveCount(0);
  });

  test('runs the solver with default parameters and shows the report', async ({ page }) => {
    test.setTimeout(120000);
    await page.locator('#btn-run').click();
    await expect(page.locator('#sim-report')).toBeVisible({ timeout: 90000 });
  });

  test('runs the solver on a different road profile', async ({ page }) => {
    test.setTimeout(120000);
    const select = page.locator('#qcar-road-profile');
    const values = await select.locator('option').evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value));
    const other = values.find((v) => v !== (values[0] ?? ''));
    expect(other, 'road profile selector should offer more than one profile').toBeTruthy();
    await select.selectOption(other!);
    await page.locator('#btn-run').click();
    await expect(page.locator('#sim-report')).toBeVisible({ timeout: 90000 });
  });

  // Boundary cases (replace tier2.spec.ts "Feature 1 (Boundary)", which expected messages the app
  // never shows). Messages are from frontend/lib/qcarParams.ts validateQCarParams.
  test('zero damping is rejected with the strictly-positive message', async ({ page }) => {
    const c = page.locator('#damping');
    await c.fill('0');
    await c.press('Enter');
    await expect(page.getByTestId('qcar-param-error')).toContainText(/Damping \(c\) must be strictly positive/);
    await expect(page.locator('#sim-report')).toHaveCount(0);
  });

  test('zero spring rate is rejected with the strictly-positive message', async ({ page }) => {
    const k = page.locator('#spring-rate');
    await k.fill('0');
    await k.press('Enter');
    await expect(page.getByTestId('qcar-param-error')).toContainText(/Spring Rate \(k_s\) must be strictly positive/);
  });

  test('an extremely low sprung mass is clamped to 1 kg, not accepted', async ({ page }) => {
    const mass = page.locator('#sprung-mass');
    await mass.fill('0.001');
    await mass.press('Enter');
    await expect(mass).toHaveValue('1');
  });
});
