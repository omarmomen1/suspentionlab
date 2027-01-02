import { describe, expect, it } from "vitest";
import { sessionGateAction } from "../lib/entitlementCheck";

/**
 * The sign-in bounce: a signed-in visitor pressed a link and landed back on /auth/login. On a free
 * instance the first request after a spin-up takes 30 to 45 s, /auth/me ran out of its own timeout,
 * and the page read "no user yet" as "not signed in".
 *
 * A check that did not come back is not a refusal. These are the four states a page can be in when
 * the check settles, and what it must do in each.
 */
describe("what a page does about the session check", () => {
  it("waits while the check is still running", () => {
    expect(sessionGateAction({ authLoading: true, hasUser: false, entitlement: "loading" })).toBe("wait");
  });

  it("proceeds when there is a user", () => {
    expect(sessionGateAction({ authLoading: false, hasUser: true, entitlement: "ready" })).toBe("proceed");
  });

  it("waits, and never redirects, when the check did not come back", () => {
    // This is the cold start: unanswered, not anonymous.
    expect(sessionGateAction({ authLoading: false, hasUser: false, entitlement: "failed" })).toBe("wait");
  });

  it("sends a genuinely anonymous visitor to sign in", () => {
    // The server answered and there is no session. That is an answer, so the page acts on it.
    expect(sessionGateAction({ authLoading: false, hasUser: false, entitlement: "ready" })).toBe("signed-out");
  });

  it("waits while a retry is in flight, and when no state was ever set", () => {
    // retryEntitlement() puts the state back to "loading" with authLoading false: redirecting then
    // would bounce the visitor out of the page they just asked to check again.
    expect(sessionGateAction({ authLoading: false, hasUser: false, entitlement: "loading" })).toBe("wait");
    expect(sessionGateAction({ authLoading: false, hasUser: false, entitlement: null })).toBe("wait");
  });
});
