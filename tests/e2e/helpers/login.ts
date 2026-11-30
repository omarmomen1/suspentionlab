import { expect, Page } from '@playwright/test';

// Local CI seed account only. Never use against production.
export async function login(page: Page) {
  // Each isolated context is an unauthenticated IP for the real 15/min login gate.
  // Pace the suite below that gate rather than disabling it or retrying 429s.
  await page.waitForTimeout(5000);
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  const responsePromise = page.waitForResponse((res) => new URL(res.url()).pathname.endsWith('/auth/login') && res.request().method() === 'POST');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  const response = await responsePromise;
  expect(response.status(), `seed login HTTP ${response.status()}: ${await response.text()}`).toBe(200);
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}
