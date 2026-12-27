import { expect, Page } from '@playwright/test';

function requiredEnv(name: string): string { const value = process.env[name]; if (!value) throw new Error(`Missing CI seed environment variable: ${name}`); return value; }

// Local CI seed account only. Never use against production.
//
// Each isolated context is an unauthenticated IP for the real 15/min login gate, so the suite
// paces itself below that gate rather than disabling it. The gate still trips when several pull
// requests run at once, because their runners share an egress address: a 429 here says the gate
// is working, not that the credentials are wrong. Back off and try again so a branch is not
// failed for its neighbours' traffic, and say plainly when the gate was what refused us, so a
// real credential failure is never mistaken for rate limiting.
const LOGIN_ATTEMPTS = 3;
const RATE_LIMIT_BACKOFF_MS = 25000;

export async function login(page: Page) {
  await page.waitForTimeout(5000);
  for (let attempt = 1; attempt <= LOGIN_ATTEMPTS; attempt += 1) {
    await page.goto('/auth/login');
    await page.waitForSelector('#login-email');
    await page.fill('#login-email', requiredEnv('SL_E2E_EMAIL'));
    await page.fill('#login-password', requiredEnv('SL_E2E_PASSWORD'));
    const responsePromise = page.waitForResponse((res) => new URL(res.url()).pathname.endsWith('/auth/login') && res.request().method() === 'POST');
    await page.getByRole('button', { name: /sign in|log in/i }).click();
    const response = await responsePromise;
    const status = response.status();
    if (status === 200) {
      await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
      return;
    }
    const body = await response.text();
    if (status !== 429) {
      throw new Error(`seed login HTTP ${status}: ${body}`);
    }
    if (attempt === LOGIN_ATTEMPTS) {
      throw new Error(
        `seed login was rate limited (HTTP 429) on all ${LOGIN_ATTEMPTS} attempts, ${RATE_LIMIT_BACKOFF_MS / 1000}s apart. ` +
          `The login gate refused this run, which says nothing about the credentials or the code under test: ${body}`,
      );
    }
    await page.waitForTimeout(RATE_LIMIT_BACKOFF_MS);
  }
}
