import { describe, it, expect, beforeAll } from "vitest";
import { NextRequest } from "next/server";
import { hasSessionHint } from "../lib/sessionHint";
import { loginPageAction, credentialsWereRefused } from "../lib/loginPageGate";

// The guard is only active when the frontend host has a JWT secret; that is what makes
// a request with no cookie redirect at all. Set it before the module is imported.
let middleware: (req: NextRequest) => Promise<Response>;

beforeAll(async () => {
  process.env.JWT_SECRET = "test-secret-for-middleware";
  middleware = (await import("../middleware")).default as any;
});

const req = (path: string, cookies: Record<string, string> = {}) => {
  const r = new NextRequest(new URL(`https://studio.example${path}`));
  for (const [k, v] of Object.entries(cookies)) r.cookies.set(k, v);
  return r;
};

const isRedirectTo = (res: Response, path: string) =>
  res.status >= 300 && res.status < 400 && (res.headers.get("location") || "").startsWith(`https://studio.example${path}`);

describe("the login page is reachable with any cookie, live or dead", () => {
  it("does not bounce /auth/login on a signature-valid token alone", async () => {
    // A revoked token still carries a valid signature; middleware cannot tell. The page
    // must render so it can ask /auth/me and clear the dead cookie.
    const res = await middleware(req("/auth/login", { sl_token: "a.b.c", sl_refresh_token: "r.r.r" }));
    expect(isRedirectTo(res, "/quarter-car")).toBe(false);
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });

  it("still sends a visitor with no cookie at all to the login page", async () => {
    const res = await middleware(req("/quarter-car"));
    expect(isRedirectTo(res, "/auth/login")).toBe(true);
    expect(res.headers.get("location")).toContain("redirect=%2Fquarter-car");
  });

  it("lets a cookie-bearing request reach the app route; the backend decides", async () => {
    const res = await middleware(req("/quarter-car", { sl_token: "a.b.c" }));
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });
});

describe("a browser that signed in before is not a first-time visitor", () => {
  it("reads the readable session cookies as evidence of a past session", () => {
    expect(hasSessionHint("sl_authed=1")).toBe(true);
    expect(hasSessionHint("theme=dark; sl_authed=1; csrf_token=abc")).toBe(true);
    expect(hasSessionHint("csrf_token=abc")).toBe(true);
  });

  it("says no for an empty jar or unrelated cookies", () => {
    expect(hasSessionHint("")).toBe(false);
    expect(hasSessionHint("theme=dark")).toBe(false);
    expect(hasSessionHint("not_sl_authed=1")).toBe(false);
  });
});

describe("the sign-in page decides from the server's answer", () => {
  const revoked = {
    type: "https://api.suspensionlab.com/errors/token_revoked",
    status: 401,
    detail: "Token has been revoked.",
  };

  it("a live session goes where the visitor was headed", () => {
    expect(loginPageAction({ ok: true, status: 200 }, { email: "a@b.c" })).toBe("enter");
  });

  it("a refused cookie is cleared, not bounced or ignored", () => {
    expect(credentialsWereRefused(revoked)).toBe(true);
    expect(loginPageAction({ ok: false, status: 401 }, revoked)).toBe("clear");
    expect(loginPageAction({ ok: false, status: 401 }, { type: "https://x/errors/token_expired" })).toBe("clear");
    expect(loginPageAction({ ok: false, status: 401 }, { code: "token_invalid" })).toBe("clear");
  });

  it("no session, or a check that did not answer, shows the form", () => {
    expect(loginPageAction({ ok: false, status: 401 }, { type: "https://x/errors/auth_required" })).toBe("form");
    expect(loginPageAction({ ok: false, status: 500 }, { detail: "boom" })).toBe("form");
    expect(loginPageAction({ ok: false, status: 401 }, null)).toBe("form");
  });
});
