/**
 * Settings > Security & Sessions told the reader to email support to change a password, so an
 * account whose password was disclosed had no way to rotate it. The form posts the current and the
 * new password to the change endpoint; these tests drive the decisions the form makes, which are the
 * ones a password form gets wrong: what it says on a wrong current password, what it says when the
 * change lands, and what it keeps in the fields.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

import { problemFromResponse, validateChange, CHANGE_PASSWORD_ENDPOINT, MIN_PASSWORD_LENGTH } from "../components/ChangePasswordCard";
import { isAuthEndpointUrl } from "../lib/api";
import {
  AFTER_PASSWORD_CHANGE_ROUTE,
  PASSWORD_CHANGED_NOTICE,
  finishPasswordChange,
  passwordChangedNotice,
} from "../lib/passwordChanged";

describe("a refused password change says which failure it was", () => {
  it("names the current password when the server rejects it", () => {
    const p = problemFromResponse(401, { detail: "Invalid credentials" });
    expect(p.field).toBe("current");
    expect(p.message).toContain("current password is not right");
    // The two failures need different actions, so they must not share a sentence.
    expect(p.message).not.toBe(problemFromResponse(422, { detail: "too short" }).message);
  });

  it("keeps the server's own sentence when it rejects the new password", () => {
    const p = problemFromResponse(400, { detail: "Password must be at least 12 characters" });
    expect(p.field).toBe("next");
    expect(p.message).toBe("Password must be at least 12 characters");
  });

  it("maps a field error to the field it belongs to", () => {
    expect(problemFromResponse(422, { detail: [{ loc: ["body", "current_password"], msg: "wrong" }] }).field).toBe("current");
    expect(problemFromResponse(422, { detail: [{ loc: ["body", "new_password"], msg: "weak" }] }).field).toBe("next");
  });

  it("does not claim the password changed when the server did not answer", () => {
    const p = problemFromResponse(502, {});
    expect(p.message).toContain("unchanged");
  });
});

describe("a refused current password is not a session expiry", () => {
  it("keeps the change route out of the refresh-and-reauth path", () => {
    // apiFetch answers a 401 on any other endpoint by refreshing and, when that fails, opening the
    // re-auth modal. On this route a 401 is a wrong password, and the modal said "session expired"
    // over a form that had just said "that current password is not right".
    expect(isAuthEndpointUrl("https://x/api/v1/auth/change-password")).toBe(true);
    expect(isAuthEndpointUrl("https://x/api/v1/auth/login")).toBe(true);
    expect(isAuthEndpointUrl("https://x/api/v1/runs")).toBe(false);
  });

  it("still says the session ended when the server says the request was unauthenticated", () => {
    const p = problemFromResponse(401, { detail: "auth_required" });
    expect(p.field).toBeNull();
    expect(p.message).toContain("session has ended");
  });
});

describe("the form refuses what it can see is wrong, before the round trip", () => {
  it("refuses a new password equal to the current one", () => {
    // The production audit's first finding: current v1, new v1, confirm v1 went to the success alert.
    const p = validateChange("a-long-password-1", "a-long-password-1", "a-long-password-1");
    expect(p).not.toBeNull();
    expect(p!.field).toBe("next");
    expect(p!.message).toContain("same as the current one");
  });

  it("refuses a new password shorter than the rule the form states", () => {
    const p = validateChange("old-password-1", "short", "short");
    expect(p!.field).toBe("next");
    expect(p!.message).toContain(String(MIN_PASSWORD_LENGTH));
  });

  it("refuses a mismatch and an empty field", () => {
    expect(validateChange("old-password-1", "a-long-new-one", "a-different-one")!.field).toBe("confirm");
    expect(validateChange("", "a-long-new-one", "a-long-new-one")!.field).toBe("current");
  });

  it("lets a real change through", () => {
    expect(validateChange("old-password-1", "a-brand-new-long-one", "a-brand-new-long-one")).toBeNull();
  });
});

describe("the form states its own rule and asks the browser for it", () => {
  const src = require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "components", "ChangePasswordCard.tsx"), "utf8");

  it("says the rule under the field, before submit", () => {
    expect(src).toContain('data-testid="new-password-rule"');
    expect(src).toContain("At least {MIN_PASSWORD_LENGTH} characters");
  });

  it("carries required and minLength on the inputs", () => {
    expect((src.match(/\brequired\b/g) || []).length).toBeGreaterThanOrEqual(3);
    expect((src.match(/minLength=\{MIN_PASSWORD_LENGTH\}/g) || []).length).toBe(2);
  });
});

describe("the form itself", () => {
  const src = require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "components", "ChangePasswordCard.tsx"), "utf8");

  it("posts to the change endpoint with both passwords and no third secret", () => {
    expect(CHANGE_PASSWORD_ENDPOINT).toBe("/api/v1/auth/change-password");
    expect(src).toContain("current_password: current");
    expect(src).toContain("new_password: next");
  });

  it("says the sessions were ended when the change lands", () => {
    expect(src).toContain("Every session on this account was ended");
  });

  it("clears the fields only on success, and never puts a password in a message", () => {
    const success = src.slice(src.indexOf("Password changed."));
    expect(success).toContain("setCurrent(\"\")");
    // No message interpolates a password value.
    expect(src).not.toMatch(/message:\s*`[^`]*\$\{(current|next|confirm)\}/);
  });

  it("signs the browser out before it redirects, because the server ended that session", async () => {
    // The card used to leave a signed-in shell behind a session the account no longer had. The
    // order is the assertion: a redirect first would leave the shell alive for the moment between.
    const calls: string[] = [];
    await finishPasswordChange(
      async () => {
        calls.push("logout");
      },
      (route) => {
        calls.push(`replace:${route}`);
      },
    );
    expect(calls).toEqual(["logout", `replace:${AFTER_PASSWORD_CHANGE_ROUTE}`]);
    expect(AFTER_PASSWORD_CHANGE_ROUTE).toBe("/auth/login?password_changed=1");
  });

  it("does not redirect when the sign-out did not happen", async () => {
    const calls: string[] = [];
    await expect(
      finishPasswordChange(
        async () => {
          throw new Error("sign-out failed");
        },
        (route) => {
          calls.push(`replace:${route}`);
        },
      ),
    ).rejects.toThrow("sign-out failed");
    expect(calls).toEqual([]);
  });

  it("shows the same sentence on the login page the card claims before it leaves", () => {
    expect(passwordChangedNotice("?password_changed=1")).toBe(PASSWORD_CHANGED_NOTICE);
    expect(passwordChangedNotice("?next=/garage&password_changed=1")).toBe(PASSWORD_CHANGED_NOTICE);
    expect(passwordChangedNotice("")).toBeNull();
    expect(passwordChangedNotice("?password_changed=0")).toBe(PASSWORD_CHANGED_NOTICE);
    expect(passwordChangedNotice(null)).toBeNull();
    // The sentence is the promise: it names sessions, and says this one went too.
    expect(PASSWORD_CHANGED_NOTICE).toMatch(/Every session on this account was ended/);
    expect(PASSWORD_CHANGED_NOTICE).toMatch(/including the one you changed it from/);
  });

  it("submits once per change, even if the submit arrives twice", () => {
    // A ref, not the busy state: state has not re-rendered by the time a second submit can arrive.
    expect(src).toContain("if (inFlight.current) return;");
    expect(src).toContain("inFlight.current = true;");
    expect(src).toContain("inFlight.current = false;");
  });

  it("is a real password form: three masked fields with the right autocomplete", () => {
    expect(src.match(/type="password"/g)?.length).toBe(3);
    expect(src).toContain('autoComplete="current-password"');
    expect(src.match(/autoComplete="new-password"/g)?.length).toBe(2);
  });
});
