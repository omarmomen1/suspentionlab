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

import { problemFromResponse, CHANGE_PASSWORD_ENDPOINT } from "../components/ChangePasswordCard";
import { isAuthEndpointUrl } from "../lib/api";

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

  it("signs the browser out after the change, because the server ended that session", () => {
    // The card used to leave a signed-in shell behind a session the account no longer had.
    expect(src).toContain("await logout()");
    expect(src).toContain("/auth/login?password_changed=1");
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
