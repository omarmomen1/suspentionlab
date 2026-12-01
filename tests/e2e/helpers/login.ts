import { expect, Page } from '@playwright/test';

// CI seed account only. Credentials come from the environment (SL_SEED_EMAIL, SL_SEED_PASSWORD), the CI job
// generates a per-run password and seeds the same value as DEMO_ADMIN_PASSWORD. Never use against production.
function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Missing required test environment variable: ${name}`);
  return value;
}

export async function login(page: Page) {
  // Each isolated context is an unauthenticated IP for the real 15/min login gate.
  // Pace the suite below that gate rather than disabling it or retrying 429s.
  await page.waitForTimeout(5000);
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', requiredEnv('SL_SEED_EMAIL'));
  await page.fill('#login-password', requiredEnv('SL_SEED_PASSWORD'));
  const responsePromise = page.waitForResponse((res) => new URL(res.url()).pathname.endsWith('/auth/login') && res.request().method() === 'POST');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  const response = await responsePromise;
  expect(response.status(), `seed login HTTP ${response.status()}: ${await response.text()}`).toBe(200);
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}
