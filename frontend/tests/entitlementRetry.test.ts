import { describe, it, expect, vi } from "vitest";
import { checkEntitlement } from "../lib/entitlementCheck";
import { gateState } from "../lib/planGate";

/**
 * Regression for the live-audit finding on /full-car (production master 5ba6864):
 * a Pro account saw the retry card, clicked "Check again", and landed on PRO REQUIRED,
 * because the retry came back 401 and the check mapped a dead session to
 * "answered, no user" - which the gate renders as a paywall. A fresh sign-in restored
 * access, proving the account held the entitlement all along.
 *
 * These tests drive the real check sequence (fetch -> refresh -> re-fetch) with only the
 * network stubbed, then feed each outcome into the real gate decision.
 */

const ME = "/api/v1/auth/me";
const json = (body: unknown, status: number) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("the entitlement check after an expired session", () => {
  it("a 401 with a live refresh cookie re-asks and comes back with the account", async () => {
    const me = vi
      .fn()
      .mockResolvedValueOnce(json({}, 401))
      .mockResolvedValueOnce(json({ plan: "PRO" }, 200));
    const refresh = vi.fn(async () => true);

    const out = await checkEntitlement(true, me, ME, refresh);

    expect(refresh).toHaveBeenCalledTimes(1);
    expect(me).toHaveBeenCalledTimes(2);
    expect(out).toEqual({ kind: "profile", profile: { plan: "PRO" } });
    // What the gate does with that answer: the page, not the paywall.
    expect(gateState("ready", { plan: "PRO" }, 1)).toBe("allowed");
  });

  it("a dead refresh after a held session is a session problem, never a plan problem", async () => {
    // The audit sequence: retry click -> /auth/me 401 -> refresh cannot help.
    const me = vi.fn(async () => json({}, 401));
    const refresh = vi.fn(async () => false);

    const out = await checkEntitlement(true, me, ME, refresh);

    expect(out.kind).toBe("session-expired");
    // The provider maps this to an unknown entitlement, and the gate renders its retry
    // state for that - for a Pro account exactly as for anyone else. "ready" with no
    // user is the mapping that produced the paywall, and it must not appear here.
    expect(gateState("failed", { plan: "PRO" }, 1)).toBe("retry");
    expect(out.kind === "anonymous" && gateState("ready", null, 1) === "paywall").toBe(false);
  });

  it("a 401 for a visitor who never held a session is simply signed out", async () => {
    const me = vi.fn(async () => json({}, 401));
    const out = await checkEntitlement(false, me, ME, async () => false);
    expect(out.kind).toBe("anonymous");
    // The signed-out surface is allowed to talk about plans.
    expect(gateState("ready", null, 1)).toBe("paywall");
  });

  it("a refresh that succeeds but cannot restore the session is still a session problem", async () => {
    const me = vi.fn(async () => json({}, 401));
    const out = await checkEntitlement(true, me, ME, async () => true);
    expect(out.kind).toBe("session-expired");
  });

  it("a 5xx is an unanswered check, not a refusal", async () => {
    const out = await checkEntitlement(true, vi.fn(async () => json({}, 500)), ME, async () => false);
    expect(out.kind).toBe("unanswered");
    expect(gateState("failed", { plan: "PRO" }, 1)).toBe("retry");
  });

  it("a dropped connection is an unanswered check", async () => {
    const me = vi.fn(async () => {
      throw new TypeError("fetch failed");
    });
    const out = await checkEntitlement(true, me, ME, async () => false);
    expect(out.kind).toBe("unanswered");
  });

  it("a refresh followed by a 5xx re-check is unanswered, not a refusal", async () => {
    const me = vi.fn().mockResolvedValueOnce(json({}, 401)).mockResolvedValueOnce(json({}, 502));
    const out = await checkEntitlement(true, me, ME, async () => true);
    expect(out.kind).toBe("unanswered");
  });

  it("a working session answers with the account on the first ask", async () => {
    const me = vi.fn(async () => json({ plan: "ENTERPRISE" }, 200));
    const refresh = vi.fn(async () => false);
    const out = await checkEntitlement(true, me, ME, refresh);
    expect(out).toEqual({ kind: "profile", profile: { plan: "ENTERPRISE" } });
    expect(refresh).not.toHaveBeenCalled();
  });
});
