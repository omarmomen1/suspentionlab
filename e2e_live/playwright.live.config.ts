import { defineConfig, devices } from '@playwright/test';

// Manual-only config for the live-account specs in this folder. Never referenced by CI.
export default defineConfig({
  testDir: '.',
  testMatch: ['*.spec.ts'],
  retries: 0,
  use: { baseURL: process.env.PLAYWRIGHT_BASE_URL },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
