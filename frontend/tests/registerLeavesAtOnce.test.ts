/**
 * A signup the server accepted must leave the page at once.
 *
 * Measured on the live build f20b46d1: /auth/register created the account and set the
 * session, then left the person on the same empty form - no success message, no redirect,
 * URL still /auth/register after six seconds - so a first-time buyer pressed Create Account
 * a second time. The cause is in `register()`: after the 201 it awaited the profile fetch
 * (/auth/me), so on a cold backend the page waited for a second round trip before navigating.
 *
 * Reproduced here against the real AuthProvider with the profile request never answering:
 * `register()` has to resolve anyway, because the account already exists.
 */
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { AuthProvider, useAuth } from "../contexts/AuthContext";

type AnyAuth = {
  register: (email: string, password: string, name: string) => Promise<unknown>;
};

function mountAuth(): AnyAuth {
  let captured: AnyAuth | null = null;
  function Probe() {
    captured = useAuth() as unknown as AnyAuth;
    return null;
  }
  renderToStaticMarkup(React.createElement(AuthProvider, null, React.createElement(Probe)));
  if (!captured) throw new Error("AuthProvider did not render");
  return captured;
}

const CREATED = {
  user_id: "11111111-1111-1111-1111-111111111111",
  email: "new-team@example.com",
  name: "New Team",
  plan: "TRIAL",
  onboarding_complete: false,
};

afterEach(() => {
  vi.unstubAllGlobals();
});

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("register() returns as soon as the account exists", () => {
  it("resolves even while the profile fetch is still in flight", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (String(url).includes("/auth/register")) {
          return {
            ok: true,
            status: 201,
            json: async () => CREATED,
            text: async () => JSON.stringify(CREATED),
            headers: { get: () => "application/json" },
          } as unknown as Response;
        }
        // /auth/me never answers: a cold backend, a dropped connection, a hung proxy.
        return new Promise<Response>(() => {});
      }),
    );

    const auth = mountAuth();
    const outcome = await Promise.race([
      auth.register("new@example.com", "Correct-Horse-9!Battery", "New Team").then(() => "resolved"),
      new Promise((resolve) => setTimeout(() => resolve("still waiting"), 250)),
    ]);
    expect(outcome, "register() waited for the profile fetch after the account was created").toBe("resolved");
  });

  it("starts the profile fetch instead of awaiting it", () => {
    const src = read("contexts/AuthContext.tsx");
    const start = src.indexOf("const register = useCallback");
    const end = src.indexOf("const logout = useCallback", start);
    const registerBody = src.slice(start, end > start ? end : undefined);
    expect(registerBody).toContain("void fetchMe(true);");
    expect(registerBody).not.toContain("await fetchMe(true);");
  });
});
