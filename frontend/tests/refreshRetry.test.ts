import { describe, it, expect, vi, afterEach } from "vitest";
import { apiFetch, tryRefreshSession } from "../lib/api";
import { beginSession, beginSignOut } from "../lib/signOut";

/**
 * Regression for the live production findings F26/F27 on 137b0fb:
 *
 * F27 — "Revoke All Other Sessions" never reduced the session count server-side.
 * Cause: apiFetch/fetchWithAuth capture the X-CSRF-Token header ONCE. When the first
 * attempt 401s and the session refresh succeeds, the refresh response ROTATES the
 * csrf_token cookie (auth_routes.py sets a fresh csrf_token on every rotation), but the
 * retry replays the STALE header against the NEW cookie. The backend double-submit check
 * (security/auth.py verify_api_key) rejects it with a 401, so the mutation never reaches
 * the route handler: the DELETE that ends the sessions is silently dropped and the
 * button's catch only logs it.
 *
 * F26 — the last unguarded refresh path. tryRefreshSession itself had no sign-out guard:
 * a refresh already in flight when a deliberate sign-out begins still fires and races
 * clear-cookie server-side (blacklist vs rotation), which poisons the session chain and
 * makes the NEXT fresh load of an authed page read as an expired session.
 *
 * These tests drive the real apiFetch and tryRefreshSession with only fetch, window and
 * document stubbed.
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

describe("a retry after a session refresh must use the rotated CSRF token", () => {
  it("revoke-all: the retried DELETE carries the csrf_token the refresh just rotated", async () => {
    stubWindow();
    beginSession();
    const jar = { cookie: "csrf_token=OLD-CSRF" };
    vi.stubGlobal("document", jar);

    const seen: { url: string; csrf: string | null; method: string }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        const headers = (init?.headers ?? {}) as Record<string, string>;
        seen.push({ url, method, csrf: headers["X-CSRF-Token"] ?? null });
        if (url.includes("/auth/refresh")) {
          // The real backend rotates the csrf_token cookie on every refresh.
          jar.cookie = "csrf_token=NEW-CSRF";
          return json({ status: "ok" }, 200);
        }
        if (seen.filter((s) => s.url.includes("/auth/sessions")).length === 1) {
          return json({ detail: "stale access token" }, 401); // first attempt
        }
        return json({ status: "ok", message: "All other sessions revoked" }, 200); // retry
      })
    );

    const res = await apiFetch("/api/v1/auth/sessions", { method: "DELETE" });

    const retry = seen.filter((s) => s.url.includes("/auth/sessions"))[1];
    expect(retry).toBeDefined();
    // The retry must present the cookie value the refresh rotation just set, or the
    // backend double-submit check rejects the mutation and no session is ever revoked.
    expect(retry.csrf).toBe("NEW-CSRF");
    expect(res.status).toBe(200);
  });

  it("the double-submit pair on the retry is consistent (header equals current cookie)", async () => {
    stubWindow();
    beginSession();
    const jar = { cookie: "csrf_token=AAAA" };
    vi.stubGlobal("document", jar);

    const seen: { csrf: string | null }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const headers = (init?.headers ?? {}) as Record<string, string>;
        if (url.includes("/auth/refresh")) {
          jar.cookie = "csrf_token=BBBB";
          return json({}, 200);
        }
        seen.push({ csrf: headers["X-CSRF-Token"] ?? null });
        return seen.length === 1 ? json({}, 401) : json({}, 200);
      })
    );

    await apiFetch("/api/v1/billing/verify-license", { method: "POST" }).catch(() => {});

    expect(seen[1].csrf).toBe("BBBB");
  });
});

describe("the shared session refresh stands down during a deliberate sign-out", () => {
  it("a refresh requested while sign-out is in effect is not attempted at all", async () => {
    stubWindow();
    beginSignOut();
    const fetchMock = vi.fn(async () => json({}, 200));
    vi.stubGlobal("fetch", fetchMock);

    const refreshed = await tryRefreshSession();

    expect(refreshed).toBe(false);
    // No POST /auth/refresh may leave the tab: it would race clear-cookie server-side
    // (blacklist vs rotation) and poison the session chain the next fresh load reads.
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("a refresh outside sign-out still fires (no regression for real expiries)", async () => {
    stubWindow();
    beginSession();
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => json({}, 200));
    vi.stubGlobal("fetch", fetchMock);

    const refreshed = await tryRefreshSession();

    expect(refreshed).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain("/auth/refresh");
  });
});
