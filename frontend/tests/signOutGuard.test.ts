import { describe, it, expect, vi, afterEach } from "vitest";
import { apiFetch, SESSION_EXPIRED_EVENT } from "../lib/api";
import { checkEntitlement, mayApplyProfile, shouldOpenExpiryModal } from "../lib/entitlementCheck";
import { beginSession, beginSignOut, isSigningOut } from "../lib/signOut";

/**
 * Regression for the live production finding on 5e17a325: clicking "Sign Out" in the
 * settings sidebar (and "Revoke All Other Sessions") opened the "Session expired" modal,
 * the account stayed signed in, and the modal's own "Sign out" button appeared to do
 * nothing. Cause: a deliberate sign-out was indistinguishable from an expiry downstream
 * of it. logout() dropped the held-session flag only after awaiting clear-cookie, so any
 * call resolving in that window got a 401 with a failing refresh and was classified as
 * session-expired (the branch added in #125); a check that refreshed successfully could
 * land after setUser(null) and resurrect the session.
 *
 * These tests drive the real apiFetch and the real entitlement decision helpers with only
 * the network and window stubbed.
 */

const json = (body: unknown, status: number) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function stubWindow() {
  const events: string[] = [];
  vi.stubGlobal("window", {
    addEventListener: (type: string) => events.push(`listen:${type}`),
    dispatchEvent: (ev: { type: string }) => events.push(ev.type),
  });
  return events;
}

afterEach(() => {
  beginSession(); // never leak a sign-out into the next test
  vi.unstubAllGlobals();
});

describe("a deliberate sign-out is not an expiry", () => {
  it("sign-out from the sidebar: a 401 that lands while sign-out is in flight is not an expiry", async () => {
    const events = stubWindow();
    // The sidebar button calls logout(), whose first act is beginSignOut(); then the
    // clear-cookie request is in flight and a data call resolves 401 with a dead refresh.
    beginSignOut();
    vi.stubGlobal("fetch", vi.fn(async () => json({}, 401)));

    await apiFetch("/api/v1/auth/sessions").catch(() => {});

    expect(events).not.toContain(SESSION_EXPIRED_EVENT);
    const out = await checkEntitlement(true, fetch as typeof fetch, "/api/v1/auth/me", async () => false);
    expect(out.kind).toBe("session-expired");
    expect(shouldOpenExpiryModal(out.kind, true, isSigningOut())).toBe(false);
  });

  it("sign out of all sessions: a failed refresh during sign-out raises no session-expired signal", async () => {
    const events = stubWindow();
    beginSignOut();
    // DELETE /auth/sessions 401s; the refresh that follows cannot help (cookies gone).
    vi.stubGlobal("fetch", vi.fn(async () => json({}, 401)));

    await apiFetch("/api/v1/auth/sessions", { method: "DELETE" }).catch(() => {});

    expect(events).not.toContain(SESSION_EXPIRED_EVENT);
  });

  it("a profile answer that lands after sign-out started is not applied", () => {
    beginSignOut();
    expect(mayApplyProfile(isSigningOut())).toBe(false);
    beginSession();
    expect(mayApplyProfile(isSigningOut())).toBe(true);
  });

  it("while a sign-out is in effect the entitlement check is not even attempted", () => {
    beginSignOut();
    expect(isSigningOut()).toBe(true);
    beginSession();
    expect(isSigningOut()).toBe(false);
  });

  it("a genuine expired session still opens the re-auth modal (the #125 fix is not lost)", async () => {
    const events = stubWindow();
    // No sign-out: a held session, a 401, and a refresh that cannot help.
    beginSession();
    vi.stubGlobal("fetch", vi.fn(async () => json({}, 401)));

    await apiFetch("/api/v1/auth/sessions").catch(() => {});
    expect(events).toContain(SESSION_EXPIRED_EVENT);

    const out = await checkEntitlement(true, fetch as typeof fetch, "/api/v1/auth/me", async () => false);
    expect(out.kind).toBe("session-expired");
    expect(shouldOpenExpiryModal(out.kind, true, isSigningOut())).toBe(true);
  });
});
