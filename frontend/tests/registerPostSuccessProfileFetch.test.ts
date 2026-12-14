/**
 * Can a signup that the server accepted (201, account and trial created) still
 * end with the register page's failure banner?
 *
 * The register page shows the banner when `register()` rejects. `register()`
 * awaits the profile fetch (`fetchMe`) after the 201, so the question is whether
 * a failed profile fetch can make `register()` reject. This runs the real
 * AuthProvider and the real `register()` with a mocked network, and checks what
 * the page would see.
 */
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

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

function jsonResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
    headers: { get: () => "application/json" },
  } as unknown as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

const CREATED = {
  user_id: "11111111-1111-1111-1111-111111111111",
  email: "new-team@example.com",
  name: "New Team",
  plan: "TRIAL",
  onboarding_complete: false,
};

describe("signup that the server accepted", () => {
  it("resolves even when the follow-up profile fetch answers 500", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(String(url));
        if (String(url).includes("/auth/register")) return jsonResponse(201, CREATED);
        return jsonResponse(500, { detail: "Internal Server Error" });
      })
    );

    const auth = mountAuth();
    await expect(auth.register("new-team@example.com", "Testpassword1!", "New Team")).resolves.toBeUndefined();
    expect(calls.some((u) => u.includes("/auth/register"))).toBe(true);
    expect(calls.some((u) => u.includes("/auth/me"))).toBe(true);
  });

  it("resolves even when the follow-up profile fetch throws at the network level", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (String(url).includes("/auth/register")) return jsonResponse(201, CREATED);
        throw new TypeError("Failed to fetch");
      })
    );

    const auth = mountAuth();
    await expect(auth.register("new-team@example.com", "Testpassword1!", "New Team")).resolves.toBeUndefined();
  });
});
