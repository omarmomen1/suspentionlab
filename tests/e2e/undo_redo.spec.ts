import { test, expect, Page } from '@playwright/test';

/**
 * undo_redo.spec.ts (OEM wave 66)
 *
 * Replaces e2e/test_undo_redo.spec.ts, which mocked /auth/me and drove /quarter-car. The quarter-car page has no
 * Undo / Redo / Reset buttons any more; /full-car and /half-car do (title="Undo (Ctrl+Z)", "Redo (Ctrl+Y)",
 * "Reset to Defaults"), backed by hooks/useUndoRedo. This runs against /full-car with the CI seed user.
 */

async function login(page: Page) {
  await page.goto('/auth/login');
  await page.waitForSelector('#login-email');
  await page.fill('#login-email', 'james@company.com');
  await page.fill('#login-password', 'admin123!');
  await page.getByRole('button', { name: /sign in|log in/i }).click();
  await expect(page).not.toHaveURL(/\/auth\/login/, { timeout: 15000 });
}

test.describe('Full car undo / redo / reset', () => {
  test('a parameter change can be undone, redone and reset', async ({ page }) => {
    await login(page);
    await page.goto('/full-car');
    const undo = page.locator('button[title="Undo (Ctrl+Z)"]');
    const redo = page.locator('button[title="Redo (Ctrl+Y)"]');
    const reset = page.locator('button[title="Reset to Defaults"]');
    await expect(undo).toBeVisible();
    await expect(undo).toBeDisabled(); // nothing to undo on a fresh page

    const input = page.locator('input[type="number"]').first();
    await expect(input).toBeVisible();
    const initial = await input.inputValue();
    const changed = String(Number(initial) + 111);
    await input.fill(changed);
    await input.press('Tab');
    await expect(input).toHaveValue(changed);

    await expect(undo).toBeEnabled();
    await undo.click();
    await expect(input).toHaveValue(initial);

    await expect(redo).toBeEnabled();
    await redo.click();
    await expect(input).toHaveValue(changed);

    await reset.click();
    await expect(input).toHaveValue(initial);
  });
});
