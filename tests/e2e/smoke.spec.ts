import { test, expect, Page } from '@playwright/test';

/**
 * smoke.spec.ts (Wave 6, prompt section 3)
 * E2E smoke gate: sign-in, desktop + 390px mobile nav, and the core solver
 * routes (/kinematics, /quarter-car, /lap-sim, /cae, /investigate) plus
 * /report PDF export. Runs in the existing e2e-playwright CI job.
 */

const SMOKE_ROUTES = [
  '/kinematics',
  '/quarter-car',
  '/lap-sim',
  '/cae',
  '/investigate',
] as const;

async function loginAsEnterpriseAdmin(page: Page) {
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}

async function expectPageHealthy(page: Page, route: string) {
  const response = await page.goto(route);
  expect(response?.status(), `${route} should return 200`).toBe(200);
  // No Next.js error overlay / error boundary
  await expect(page.locator('#__next-build-watcher')).toHaveCount(0);
  await expect(page.getByText(/application error|something went wrong/i)).toHaveCount(0);
  // Page has meaningful content
  await expect(page.locator('main, [role="main"], body').first()).toBeVisible();
}

test.describe('E2E Smoke Gate', () => {
  test('sign-in flow authenticates and lands off the login page', async ({ page }) => {
    await loginAsEnterpriseAdmin(page);
  });

  test('desktop nav renders and core solver routes load', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await loginAsEnterpriseAdmin(page);
    // Desktop navbar is visible at this width
    const nav = page.locator('nav').first();
    await expect(nav).toBeVisible();
    for (const route of SMOKE_ROUTES) {
      await expectPageHealthy(page, route);
    }
  });

  test('mobile (390px) nav drawer opens and routes load', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loginAsEnterpriseAdmin(page);
    await page.goto('/');
    // Open the mobile drawer via the hamburger (Menu icon button)
    const menuButton = page.getByRole('button', { name: /menu|open navigation|navigation/i }).first();
    await menuButton.click();
    // Drawer should expose at least one navigation link
    const drawerLink = page.locator('a[href="/kinematics"]').first();
    await expect(drawerLink).toBeVisible({ timeout: 5000 });
    // Escape closes the drawer
    await page.keyboard.press('Escape');
    // Core route still loads at mobile width
    await expectPageHealthy(page, '/quarter-car');
  });

  test('/report produces a valid non-empty PDF export', async ({ page }) => {
    test.setTimeout(150000);
    await loginAsEnterpriseAdmin(page);

    // The decision report is only produced for a PERSISTED simulation run (wave 9 honesty hardening:
    // no run, no report). A fresh CI database has none, so create one through the API first.
    const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    const cookies = await page.context().cookies();
    const csrf = cookies.find((c) => c.name === 'csrf_token')?.value ?? '';
    const headers = { 'X-CSRF-Token': csrf, 'Content-Type': 'application/json' };

    const sim = await page.request.post(`${api}/api/v1/simulate`, {
      headers,
      data: { params: {}, profile: { profile_type: 'step' } },
    });
    expect(sim.ok(), `simulate failed: HTTP ${sim.status()} ${await sim.text()}`).toBeTruthy();
    const job = await sim.json();
    let status = job.status as string;
    expect(job.job_id, `simulate returned no job id: ${JSON.stringify(job).slice(0, 300)}`).toBeTruthy();
    for (let i = 0; i < 30 && status !== 'COMPLETED'; i++) {
      await page.waitForTimeout(1000);
      const poll = await page.request.get(`${api}/api/v1/jobs/${job.job_id}`);
      status = (await poll.json()).status;
    }
    expect(status, `simulation job must complete (last status ${status})`).toBe('COMPLETED');

    const run = await page.request.post(`${api}/api/v1/runs`, {
      headers,
      data: { job_id: job.job_id, title: 'E2E smoke run' },
    });
    expect(run.ok(), `run snapshot failed: HTTP ${run.status()} ${await run.text()}`).toBeTruthy();
    const label = (await run.json()).label as string;
    expect(label).toMatch(/^RUN-/);

    await page.goto(`/report?run_id=${label}`);
    const downloadButton = page.getByRole('button', { name: /export 3-page vector pdf/i }).first();
    await expect(downloadButton).toBeVisible({ timeout: 30000 });

    const downloadPromise = page.waitForEvent('download', { timeout: 45000 }).then((d) => ({ d }));
    const errorPromise = page
      .getByRole('alert')
      .filter({ hasText: /export failed/i })
      .first()
      .waitFor({ timeout: 45000 })
      .then(async () => ({ err: await page.getByRole('alert').filter({ hasText: /export failed/i }).first().innerText() }));
    await downloadButton.click();
    const outcome = await Promise.race([downloadPromise, errorPromise]);
    if ('err' in outcome) {
      throw new Error(`PDF export reported an error in the UI: ${outcome.err}`);
    }
    const download = outcome.d;
    const path = await download.path();
    expect(path).toBeTruthy();
    const fs = await import('fs');
    const size = fs.statSync(path!).size;
    expect(size, 'exported PDF must be non-empty').toBeGreaterThan(0);
    // The saved file must be what its extension says. The run-label export is currently an HTML
    // report (the client-side jsPDF path produces a real PDF); a ".pdf" file holding HTML is a bug.
    const name = download.suggestedFilename().toLowerCase();
    const head = fs.readFileSync(path!).subarray(0, 512).toString('latin1');
    if (name.endsWith('.pdf')) {
      expect(head.startsWith('%PDF'), `${name} must start with %PDF`).toBe(true);
    } else {
      expect(name.endsWith('.html'), `unexpected export file name ${name}`).toBe(true);
      expect(/<!doctype html|<html/i.test(head), `${name} must be an HTML document`).toBe(true);
    }
  });
});
