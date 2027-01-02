/**
 * One dataset load costs one model-comparison solve.
 *
 * /correlation posts to /api/v1/telemetry/compare-model, which runs the forward model
 * and takes seconds. It used to fire twice for one dataset: the CSV path called the
 * endpoint directly and the effect watching the parsed telemetry called it again, and
 * a third time whenever the vehicle record changed identity. Both answers are the same,
 * so nothing in the UI showed it, and every visit paid the CPU cost and the wait twice.
 *
 * This spec counts the requests the page itself makes. The API is answered at the
 * network layer on purpose: the assertion is about the page's trigger policy, so it
 * must not depend on solver time, on a trial budget or on database state. The real page
 * still runs its own code and decides what to request, and that is what is counted.
 *
 * If this fails with two calls after a dataset load, the duplicate is back: check the
 * solve-key wiring in app/correlation/page.tsx (lib/modelComparisonSolveKey.ts).
 */
import { test, expect } from "@playwright/test";

const COMPARE_MODEL = "/api/v1/telemetry/compare-model";

// The first navigation compiles the page in dev and the poll waits for a solve, so give
// the whole check room rather than the 30 s default.
test.setTimeout(180_000);

test.describe("correlation model comparison", () => {
  test("one dataset load costs one solve, and the button costs one more", async ({ page }) => {
    const solves: number[] = [];
    const seen: string[] = [];
    page.on("request", (r) => seen.push(`${r.method()} ${r.url()}`));
    const startedAt = Date.now();

    page.on("request", (request) => {
      if (request.method() === "POST" && request.url().includes(COMPARE_MODEL)) {
        solves.push(Date.now() - startedAt);
      }
    });

    // Write the cookie set a login actually produces, so the page renders without a login round
    // trip. The guard reads sl_token (or sl_refresh_token); sl_authed alone is not a session, and
    // a jar holding only the hint is a state no login path in this repo writes - it redirects
    // every protected page to /auth/login. The token value is never validated here because every
    // /api/v1/** request is answered at the network layer below.
    const baseURL = process.env.PLAYWRIGHT_BASE_URL || "http://localhost:3000";
    await page.context().addCookies([
      { name: "sl_token", value: "e2e-session-token", url: baseURL },
      { name: "sl_authed", value: "true", url: baseURL },
      { name: "csrf_token", value: "e2e", url: baseURL },
    ]);

    // The page asks for /api/v1/auth/me, so the session answer belongs in this handler:
    // a separate **/auth/me route registered earlier would lose to this one.
    await page.route("**/api/v1/**", (route) => {
      const url = route.request().url();
      if (url.endsWith("/auth/me")) {
        // A PRO session without a login round trip: this spec is about the page, not the
        // auth flow, and it must not spend a trial run to observe the count.
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ email: "e2e@example.com", plan: "PRO", user_id: "e2e-user", is_trial: false }),
        });
      }
      if (url.includes(COMPARE_MODEL)) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            channels: [],
            time: [0, 0.01],
            verdict_allowed: false,
            reference_source: "uploaded",
          }),
        });
      }
      return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
    });

    await page.goto("/correlation");
    const sample = page.getByRole("button", { name: "Spa GT3 CSV" });
    await expect(sample, `requests seen: ${seen.join(" | ")}`).toBeVisible({ timeout: 60000 });
    expect(solves, "no solve before a dataset is loaded").toHaveLength(0);

    await sample.click();
    await expect.poll(() => solves.length, { timeout: 30000 }).toBe(1);
    // The duplicate the old code fired arrived about 200 ms after the first call, so wait
    // long enough that a late second call would still be counted.
    await page.waitForTimeout(4000);
    expect(solves, "one dataset load must cost one solve").toHaveLength(1);

    const recalculate = page.getByRole("button", { name: /Recalculate Models/i }).first();
    await expect(recalculate).toBeVisible({ timeout: 30000 });
    await recalculate.click();
    await expect.poll(() => solves.length, { timeout: 30000 }).toBe(2);
    await page.waitForTimeout(3000);
    expect(solves, "the explicit button must cost exactly one more solve").toHaveLength(2);
  });
});
