import { describe, it, expect, vi, afterEach } from "vitest";
import * as fs from "fs";
import * as path from "path";
import { tryRefreshSession } from "../lib/api";
import { beginSession } from "../lib/signOut";

/**
 * Live findings F26 / F27 on the deployed build (audit of 4 Dec, 00:57-01:00 EET):
 *
 * F26 — /settings opened "Session expired" on 8 of 10 fresh loads while the page behind
 * it stayed signed in and listed the active sessions. Root cause: tryRefreshSession sent
 * `Content-Type: application/json` with an empty object `{}`, and the backend's
 * RefreshRequest declared `refresh_token: str` as required, so FastAPI answered 422 at
 * validation and the handler's HttpOnly-cookie fallback never ran. Every 401 in the app
 * therefore concluded "session expired", and no refresh could ever rotate or revoke.
 *
 * F27 — "Sign out of all sessions" signed the UI out cleanly and revoked nothing: the
 * button was wired to logout() (this jar only) and never called the revoke-all endpoint.
 */

const root = path.resolve(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf-8");

afterEach(() => {
  beginSession();
  vi.unstubAllGlobals();
});

describe("F26: the cookie-only refresh must not send a JSON body", () => {
  it("POSTs /auth/refresh with no body and no Content-Type header", async () => {
    vi.stubGlobal("window", { addEventListener: () => {}, dispatchEvent: () => {} });
    beginSession();
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({ url: String(input), init });
        return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
      })
    );

    const refreshed = await tryRefreshSession();

    expect(refreshed).toBe(true);
    const refresh = calls.find((c) => c.url.includes("/auth/refresh"));
    expect(refresh).toBeDefined();
    // A JSON body (even `{}`) is validated against RefreshRequest; when refresh_token was
    // required the endpoint answered 422 before the cookie fallback could run.
    expect(refresh!.init?.body).toBeUndefined();
    const headers = (refresh!.init?.headers ?? {}) as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();
  });

  it("lib/api.ts never sends an empty JSON object to the refresh endpoint", () => {
    const api = read("lib/api.ts");
    expect(api).not.toMatch(/auth\/refresh[\s\S]{0,600}?body:\s*JSON\.stringify\(\{\s*\}\)/);
  });

  it("the backend model accepts a missing refresh_token so a {} body cannot 422", () => {
    const routes = fs.readFileSync(
      path.resolve(root, "..", "src/suspensionlab/backend/api/routes/auth_routes.py"),
      "utf-8"
    );
    expect(routes).toMatch(/class RefreshRequest\(BaseModel\):[\s\S]{0,800}?refresh_token:\s*str \| None = None/);
  });
});

describe("F27: Sign out of all sessions revokes server-side before clearing this jar", () => {
  it("the labelled button runs the revoke-all endpoint, then logout", () => {
    const page = read("app/settings/page.tsx");
    const start = page.indexOf("const signOutEverywhere");
    expect(start).toBeGreaterThan(-1);
    const handler = page.slice(start, page.indexOf("};", start));
    expect(handler).toContain("revokeAllOtherSessions()");
    expect(handler).toContain("logout()");
    expect(handler.indexOf("revokeAllOtherSessions")).toBeLessThan(handler.indexOf("logout()"));
  });

  it("the button labelled 'Sign out of all sessions' uses that handler, not bare logout", () => {
    const page = read("app/settings/page.tsx");
    expect(page).toMatch(/onClick=\{signOutEverywhere\}/);
    expect(page).not.toMatch(/onClick=\{logout\}[\s\S]{0,400}?Sign out of all sessions/);
  });
});
