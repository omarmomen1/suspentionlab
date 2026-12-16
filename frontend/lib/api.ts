/**
 * Canonical frontend API client.
 *
 * Every backend call that touches an authenticated endpoint MUST go through
 * `apiFetch`: it attaches cookies (`credentials: "include"`) and the
 * `X-CSRF-Token` double-submit header the backend's `verify_api_key`
 * requires on non-GET requests. Raw `fetch()` calls silently omit these and
 * fail with 401/403 — or worse, tempt someone to weaken the backend.
 *
 * ESLint enforces this via `no-restricted-syntax` in eslint.config.mjs:
 * direct `fetch(...)` calls outside the allowlist are flagged.
 */
import { isSigningOut } from "./signOut";

export function getCsrfToken(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie.match(/(^| )csrf_token=([^;]+)/);
  return match ? match[2] : "";
}

/**
 * Wave 6: cookie-only auth. Access tokens live exclusively in HttpOnly cookies
 * and are never readable from JavaScript. Kept for compatibility; always "".
 */
export function getAuthToken(): string {
  return "";
}

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");

export function normalizeApiUrl(url: string, apiBase: string = API_BASE): string {
  if (url.startsWith("http://") || url.startsWith("https://")) {
    return url;
  }
  const cleanUrl = url.startsWith("/") ? url : `/${url}`;
  const trimmedBase = apiBase.replace(/\/+$/, "");
  if (!trimmedBase) {
    return cleanUrl;
  }
  if (cleanUrl === trimmedBase || cleanUrl.startsWith(`${trimmedBase}/`)) {
    return cleanUrl;
  }
  if (cleanUrl.startsWith("/api/")) {
    const apiRoot = trimmedBase.replace(/\/api(?:\/v\d+)?$/, "");
    return `${apiRoot}${cleanUrl}`;
  }
  return `${trimmedBase}${cleanUrl}`;
}

/** Window event fired when a 401 could not be refreshed; AuthContext listens. */
export const SESSION_EXPIRED_EVENT = "sl:session-expired";

let apiRefreshPromise: Promise<boolean> | null = null;

/** Cookie-only session refresh: the server reads the HttpOnly sl_refresh_token
 * cookie and rotates both cookies. Resolves true when the session was renewed. */
export async function tryRefreshSession(): Promise<boolean> {
  if (typeof window === "undefined") return false;
  // A deliberate sign-out is in effect: no refresh may leave this tab. One fired now
  // races clear-cookie server-side (rotation vs blacklist), and the loser's outcome —
  // re-set cookies or a reuse-detection wipe — poisons the session chain that the next
  // fresh page load reads as an expired session.
  if (isSigningOut()) return false;
  if (apiRefreshPromise) return apiRefreshPromise;

  apiRefreshPromise = (async () => {
    try {
      const refreshUrl = normalizeApiUrl("/api/v1/auth/refresh");
      // No body: the endpoint reads the HttpOnly sl_refresh_token cookie. A JSON body
      // (even `{}`) is validated against RefreshRequest, whose refresh_token field was
      // required, so FastAPI answered 422 before the handler's cookie fallback could
      // run: every browser refresh failed and any 401 became "Session expired" (F26).
      const res = await fetch(refreshUrl, {
        method: "POST",
        credentials: "include",
      });
      return res.ok;
    } catch {
      return false;
    } finally {
      apiRefreshPromise = null;
    }
  })();

  return apiRefreshPromise;
}

/**
 * Endpoints whose 401 means "this request was refused", not "the session ended".
 *
 * A wrong current password on the change-password route answers 401. Treating that like any other
 * 401 made apiFetch try a refresh, fail it, and open the re-auth modal: the form said "that current
 * password is not right" underneath a dialog saying the session had expired, which is a lie about
 * the session at the exact moment someone is trying to rotate a password.
 */
export function isAuthEndpointUrl(url: string): boolean {
  return (
    url.includes("/auth/login") ||
    url.includes("/auth/refresh") ||
    url.includes("/auth/clear-cookie") ||
    url.includes("/auth/change-password")
  );
}

export async function apiFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const fullUrl = normalizeApiUrl(url);

  const headers: Record<string, string> = {
    "X-CSRF-Token": getCsrfToken(),
    ...(options.headers as Record<string, string> ?? {}),
  };

  let res = await fetch(fullUrl, { ...options, credentials: "include", headers });

  const isAuthEndpoint = isAuthEndpointUrl(fullUrl);

  if (res.status === 401 && !isAuthEndpoint) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      // Rotated cookies ride along automatically on the retry — and the refresh ALSO
      // rotated the csrf_token cookie, so the double-submit header must be re-read:
      // replaying the stale header makes the backend reject the retry with a 401 and
      // the mutation (e.g. revoking sessions) never reaches the route handler.
      const retryHeaders: Record<string, string> = {
        "X-CSRF-Token": getCsrfToken(),
        ...(options.headers as Record<string, string> ?? {}),
      };
      res = await fetch(fullUrl, { ...options, credentials: "include", headers: retryHeaders });
    } else if (typeof window !== "undefined" && !isSigningOut()) {
      // Refresh failed: tell AuthContext so it opens the same ReAuthModal that
      // fetchWithAuth callers get (no hard logout, unsaved inputs stay mounted). A 401
      // during a deliberate sign-out is not an expiry and must never raise this.
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
  }

  return res;
}

/**
 * The API answered, and it said no.
 *
 * Carries the status and Render's routing header so a caller can tell three
 * different facts apart without parsing a message: out of quota (402), asleep
 * behind Render's hibernation 503, or impaired (5xx). The message is exactly
 * what this call threw before the class existed, so every `err.message` reader
 * and formatApiError keep working.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly renderRouting: string | null;
  /** The response body as it arrived, so a caller can show the API's own sentence rather than
   *  a reconstructed one. Empty when the body could not be read. */
  readonly body: string;

  constructor(message: string, status: number, renderRouting: string | null, body: string = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.renderRouting = renderRouting;
    this.body = body;
  }
}

/** JSON helper: apiFetch + parse + typed result, throws on !ok. */
export async function apiJson<T>(url: string, options: RequestInit = {}): Promise<T> {
  const res = await apiFetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers ?? {}) },
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new ApiError(
      `API ${res.status} ${res.statusText}: ${body.slice(0, 300)}`,
      res.status,
      res.headers.get("x-render-routing"),
      body,
    );
  }
  return (await res.json()) as T;
}
