import { test, expect, Page } from '@playwright/test';

/**
 * report_page.spec.ts (OEM wave 66)
 *
 * Replaces "Feature 3: ISO Compliance Reports" of tier1.spec.ts and tier2.spec.ts, which expected
 * an "ISO Report" generation button and standard-version dropdown that never existed. The real flow:
 * /report?run_id=<label> for a PERSISTED run (no run, no report), with section tabs including
 * "ISO 2631 Ride & NVH". The PDF download itself is covered by smoke.spec.ts.
 */

async function login(page: Page) {
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}

async function createPersistedRun(page: Page): Promise<string> {
  const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
  const cookies = await page.context().cookies();
  const csrf = cookies.find((c) => c.name === 'csrf_token')?.value ?? '';
  const headers = { 'X-CSRF-Token': csrf, 'Content-Type': 'application/json' };
  const sim = await page.request.post(`${api}/api/v1/simulate`, { headers, data: { params: {}, profile: { profile_type: 'step' } } });
  expect(sim.ok(), `simulate failed: HTTP ${sim.status()}`).toBeTruthy();
  const job = await sim.json();
  let status = job.status as string;
  for (let i = 0; i < 30 && status !== 'COMPLETED'; i++) {
    await page.waitForTimeout(1000);
    status = (await (await page.request.get(`${api}/api/v1/jobs/${job.job_id}`)).json()).status;
  }
  expect(status).toBe('COMPLETED');
  const run = await page.request.post(`${api}/api/v1/runs`, { headers, data: { job_id: job.job_id, title: 'E2E report page run' } });
  expect(run.ok(), `run snapshot failed: HTTP ${run.status()}`).toBeTruthy();
  const label = (await run.json()).label as string;
  expect(label).toMatch(/^RUN-/);
  return label;
}

test.describe('Official report page', () => {
  test('a persisted run shows its label, the ISO 2631 section and the PDF button', async ({ page }) => {
    test.setTimeout(150000);
    await login(page);
    const label = await createPersistedRun(page);
    await page.goto(`/report?run_id=${label}`);
    await expect(page.getByText(new RegExp(`Run: ${label}`))).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole('button', { name: /export 3-page vector pdf/i }).first()).toBeVisible();
    await page.getByRole('button', { name: /ISO 2631 Ride & NVH/i }).click();
    await expect(page.getByText(/ISO 2631/i).first()).toBeVisible();
  });

  test('the report API refuses a decision report without a persisted run', async ({ page }) => {
    await login(page);
    const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    const cookies = await page.context().cookies();
    const csrf = cookies.find((c) => c.name === 'csrf_token')?.value ?? '';
    const res = await page.request.post(`${api}/api/v1/reports/decision_report`, {
      headers: { 'X-CSRF-Token': csrf, 'Content-Type': 'application/json' },
      data: { format: 'pdf' },
    });
    expect(res.status()).toBe(422);
    expect(await res.text()).toMatch(/persisted simulation run/i);
  });
});
