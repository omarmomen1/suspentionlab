/**
 * Getting back into your own work after a session expires.
 *
 * Measured on the live build on 15 December, on a browser that had no session at all: the
 * sign-in page opened the "Session expired" modal over the top of the sign-in card, the
 * sentence asked the reader to "re-enter your password", and pressing Continue with only
 * the password filled did nothing at all - no error, no request that mattered, the same
 * modal. Filling the email as well signed in, and then left the reader on /auth/login with
 * a live session and no idea they were through.
 *
 * Three separate defects, so three sets of behaviour tests rather than a grep for sentences.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

import {
  isAuthRoute,
  reAuthSubmitError,
  reAuthSuccessTarget,
  shouldOpenExpiryModal,
} from "../lib/entitlementCheck";
import { HINT_COOKIES, hasSessionHint, hintCookieExpiry } from "../lib/sessionHint";

const root = path.resolve(import.meta.dirname, "..");

describe("the session-expired modal does not open on an auth route", () => {
  it("opens on a work page for a tab that held a session", () => {
    expect(shouldOpenExpiryModal("session-expired", true, false, "/quarter-car")).toBe(true);
    expect(shouldOpenExpiryModal("session-expired", true, false, "/handling")).toBe(true);
  });

  it("stays shut on every auth route, where a sign-in form is already on screen", () => {
    for (const route of ["/auth", "/auth/login", "/auth/register", "/auth/forgot", "/auth/login/"]) {
      expect(isAuthRoute(route), route).toBe(true);
      expect(shouldOpenExpiryModal("session-expired", true, false, route), route).toBe(false);
    }
  });

  it("stays shut for a tab that never held a session, and during a deliberate sign-out", () => {
    expect(shouldOpenExpiryModal("session-expired", false, false, "/quarter-car")).toBe(false);
    expect(shouldOpenExpiryModal("session-expired", true, true, "/quarter-car")).toBe(false);
    expect(shouldOpenExpiryModal("anonymous", true, false, "/quarter-car")).toBe(false);
  });

  it("does not treat a route that merely starts with the letters as an auth route", () => {
    expect(isAuthRoute("/authors")).toBe(false);
    expect(isAuthRoute("")).toBe(false);
  });
});

describe("Continue says what is missing instead of doing nothing", () => {
  it("refuses a password-only submit with a sentence about the email", () => {
    const message = reAuthSubmitError("", "hunter2");
    expect(message).not.toBeNull();
    expect(message).toMatch(/email/i);
  });

  it("refuses an email-only submit with a sentence about the password", () => {
    const message = reAuthSubmitError("driver@example.com", "");
    expect(message).not.toBeNull();
    expect(message).toMatch(/password/i);
  });

  it("names both when both are empty, and whitespace is not an email", () => {
    expect(reAuthSubmitError("", "")).toMatch(/email and your password/i);
    expect(reAuthSubmitError("   ", "hunter2")).not.toBeNull();
  });

  it("lets a complete pair through", () => {
    expect(reAuthSubmitError("driver@example.com", "hunter2")).toBeNull();
  });
});

describe("a successful re-auth goes somewhere from an auth route", () => {
  it("stays put on a work page, because that is where the unsaved work is", () => {
    expect(reAuthSuccessTarget("/quarter-car", "")).toBeNull();
    expect(reAuthSuccessTarget("/handling?tab=tyres", "?tab=tyres")).toBeNull();
  });

  it("leaves the sign-in page, honouring a relative redirect", () => {
    expect(reAuthSuccessTarget("/auth/login", "")).toBe("/overview");
    expect(reAuthSuccessTarget("/auth/login", "?redirect=%2Fquarter-car")).toBe("/quarter-car");
  });

  it("refuses a redirect that leaves the site", () => {
    expect(reAuthSuccessTarget("/auth/login", "?redirect=https%3A%2F%2Fevil.example")).toBe("/overview");
    expect(reAuthSuccessTarget("/auth/login", "?redirect=%2F%2Fevil.example")).toBe("/overview");
  });
});

describe("a failed sign-out cannot leave a browser claiming a session", () => {
  it("expires exactly the two cookies the page is allowed to touch", () => {
    const cookies = hintCookieExpiry();
    expect(cookies).toHaveLength(HINT_COOKIES.length);
    for (const name of HINT_COOKIES) {
      const line = cookies.find((c) => c.startsWith(`${name}=;`));
      expect(line, name).toBeDefined();
      expect(line).toMatch(/expires=Thu, 01 Jan 1970/);
      expect(line).toMatch(/path=\//);
    }
  });

  it("makes the hint unreadable afterwards", () => {
    // What the browser is left with after those Set-Cookie strings have been applied.
    expect(hasSessionHint("sl_token=abc; refresh=def")).toBe(false);
  });
});

describe("the provider wires the three fixes to the modal it renders", () => {
  const src = fs.readFileSync(path.join(root, "contexts/AuthContext.tsx"), "utf8");

  it("passes the current route to the decision that opens the modal", () => {
    const segments = src.split("shouldOpenExpiryModal(").slice(1);
    // Three call sites: the profile check, fetchWithAuth's 401, and the apiFetch event.
    expect(segments.length).toBeGreaterThanOrEqual(3);
    for (const segment of segments) {
      expect(segment.slice(0, 200)).toContain("currentPath()");
    }
  });

  it("uses the shared submit rule rather than its own early return", () => {
    expect(src).toContain("reAuthSubmitError(");
    expect(src).not.toContain("if (!emailValue.trim() || !password) return;");
  });

  it("expires the readable hint cookies when clear-cookie does not answer ok", () => {
    expect(src).toContain("hintCookieExpiry()");
    expect(src).toContain("res.ok");
  });
});
