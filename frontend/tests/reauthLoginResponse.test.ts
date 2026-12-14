import { describe, it, expect, vi, afterEach } from "vitest";
import fs from "node:fs";
import path from "node:path";

import {
  loginWithPassword,
  userFromLoginBody,
  NO_SESSION_IN_RESPONSE,
  SESSION_NOT_KEPT,
} from "../lib/authLogin";
import { NETWORK_FAILURE_MESSAGE } from "../lib/apiProblem";

/**
 * The session-expired modal closes when `login` resolves, so `login` must not resolve unless the
 * browser actually ends up signed in.
 *
 * Two production findings, both measured on production, one lease each:
 *
 * A. Continue closed the modal with no role="alert" while the app rendered signed out.
 * B. The audit then hooked fetch and found the login response was a FULL session - status 200,
 *    application/json, 999 bytes, a 355-character JWT and a user_id - served to the modal path,
 *    and the same response served to the plain form 30 seconds later, which did sign in. So a
 *    session in the body is not proof that the browser kept it, and the modal path, which never
 *    leaves the page, was the one that did not.
 */

const root = path.resolve(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf-8");

const LOGIN = "/api/v1/auth/login";
const ME = "/api/v1/auth/me";
const PROFILE = {
  user_id: "u-1",
  email: "driver@example.com",
  name: "Test Driver",
  plan: "PRO",
  onboarding_complete: true,
};

function stub(routes: Record<string, { status: number; body: unknown }>) {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      const key = Object.keys(routes).find((k) => url.includes(k));
      const r = key ? routes[key] : { status: 404, body: {} };
      return new Response(JSON.stringify(r.body), { status: r.status });
    })
  );
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("re-auth: Continue must not close unless the browser is signed in", () => {
  it("resolves only when the session survives a round trip that carries the cookies it set", async () => {
    // The reported bug: login answers 200 with a full session, and the browser still ends up
    // signed out. The check after the login is what tells those two apart.
    const calls = stub({
      [LOGIN]: { status: 200, body: { token: "jwt", ...PROFILE } },
      [ME]: { status: 401, body: { detail: "not authenticated" } },
    });

    await expect(loginWithPassword("driver@example.com", "pw", LOGIN, ME)).rejects.toThrow(
      SESSION_NOT_KEPT
    );
    // Both calls happened, in that order, and the check carried credentials.
    expect(calls.map((c) => c.url)).toEqual([LOGIN, ME]);
    expect(calls[1].init?.credentials).toBe("include");
  });

  it("resolves with the server's own profile when the session is real", async () => {
    stub({
      [LOGIN]: { status: 200, body: { token: "jwt", ...PROFILE } },
      [ME]: { status: 200, body: { ...PROFILE, name: "From The Server" } },
    });

    const user = await loginWithPassword("driver@example.com", "pw", LOGIN, ME);
    // The profile comes from the check, not from the login body: it is the same evidence the
    // plain form gets when it navigates and the app re-reads the session.
    expect(user.name).toBe("From The Server");
    expect(user.user_id).toBe("u-1");
  });

  it("does not claim a session when the 2xx body carries none", async () => {
    stub({ [LOGIN]: { status: 200, body: {} } });
    await expect(loginWithPassword("driver@example.com", "pw", LOGIN, ME)).rejects.toThrow(
      NO_SESSION_IN_RESPONSE
    );
  });

  it("does not claim a session when the body is not an object at all", async () => {
    stub({ [LOGIN]: { status: 200, body: "ok" } });
    await expect(loginWithPassword("driver@example.com", "pw", LOGIN, ME)).rejects.toThrow(
      NO_SESSION_IN_RESPONSE
    );
  });

  it("keeps the server's own sentence on a rejection", async () => {
    stub({ [LOGIN]: { status: 401, body: { detail: "Incorrect email or password." } } });
    await expect(loginWithPassword("driver@example.com", "wrong", LOGIN, ME)).rejects.toThrow(
      "Incorrect email or password."
    );
  });

  it("says the login never reached the API when a 5xx carries no problem document", async () => {
    stub({ [LOGIN]: { status: 502, body: {} } });
    await expect(loginWithPassword("driver@example.com", "pw", LOGIN, ME)).rejects.toThrow(
      NETWORK_FAILURE_MESSAGE
    );
  });

  it("does not invent a user for a body with no id", () => {
    expect(() => userFromLoginBody({ email: "driver@example.com" })).toThrow(NO_SESSION_IN_RESPONSE);
  });

  it("closes the modal only through a login that proved a session", () => {
    const ctx = read("contexts/AuthContext.tsx");

    expect(ctx).toContain("loginWithPassword");
    expect(ctx).toContain('resolveApiUrl("/auth/me")');
    expect(ctx).not.toMatch(/const data = await res\.json\(\);\s*\n\s*const userObj: AuthUser/);
    // ...and the modal still renders the failure as a role="alert" sentence rather than closing.
    expect(ctx).toContain('role="alert"');
    expect(ctx).toContain("setSessionExpired(false)");
  });

  it("leaves the page where the work was: no navigation and no reload on success", () => {
    const ctx = read("contexts/AuthContext.tsx");
    expect(ctx).toContain("{children}");
    expect(ctx).toContain("{sessionExpired && <ReAuthModal />}");
    expect(ctx).not.toContain("location.reload");
    expect(ctx).not.toContain("window.location.href =");
  });
});
