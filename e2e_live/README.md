# Live-account Playwright specs (not run in CI)

These specs were moved out of `e2e/` in wave 66. `playwright.config.ts` only matches `e2e/**` and `tests/e2e/**`,
so they no longer run in CI. They depend on things CI cannot provide: a seeded production-style account
(`owner@suspensionlab.pro`), throwaway tunnel URLs (loca.lt, trycloudflare.com) that no longer exist, or a
`scripts/create_trial_user.py` run against a real database.

Run one by hand against a deployment you control:

    PLAYWRIGHT_BASE_URL=https://your-host npx playwright test --config=e2e_live/playwright.live.config.ts e2e_live/<file>

SECURITY: several of these files contain hard-coded passwords. They are in git history. Treat every credential in
them as exposed and rotate it; then replace the literals with environment variables before using the specs again.
