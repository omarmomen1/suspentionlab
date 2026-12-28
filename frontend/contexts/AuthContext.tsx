"use client";
import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from "react";
import { EntitlementState, getUserPlanLevel, PLAN_LEVELS } from "../lib/planGate";
import {
  checkEntitlement,
  mayApplyProfile,
  reAuthSubmitError,
  reAuthSuccessTarget,
  shouldOpenExpiryModal,
} from "../lib/entitlementCheck";
import { hasSessionHint, hintCookieExpiry } from "../lib/sessionHint";
import { beginSession, beginSignOut, isSigningOut } from "../lib/signOut";
import { tryRefreshSession } from "../lib/api";
import { registerErrorFromResponse } from "../lib/registerFieldErrors";
import ReAuthGate from "../components/auth/ReAuthGate";
import { loginWithPassword } from "../lib/authLogin";

export function resolveApiUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  const envBase = (typeof process !== "undefined" && process.env?.NEXT_PUBLIC_API_URL)
    ? process.env.NEXT_PUBLIC_API_URL.replace(/\/+$/, "")
    : "";

  if (envBase) {
    if (cleanPath === envBase || cleanPath.startsWith(`${envBase}/`)) {
      return cleanPath;
    }
    if (envBase.endsWith("/api/v1") && cleanPath.startsWith("/api/v1")) {
      const basePrefix = envBase.slice(0, -"/api/v1".length);
      return `${basePrefix}${cleanPath}`;
    }
    if (envBase.endsWith("/api") && cleanPath.startsWith("/api/")) {
      const basePrefix = envBase.slice(0, -"/api".length);
      return `${basePrefix}${cleanPath}`;
    }
    return `${envBase}${cleanPath}`;
  }

  // Fall back to relative API route which Next.js rewrites to the backend
  if (cleanPath.startsWith("/api/")) {
    return cleanPath;
  }
  return `/api/v1${cleanPath}`;
}

export interface AuthUser {
  user_id: string;
  email: string;
  name: string;
  plan: "FREE" | "PRO" | "ENTERPRISE" | "TRIAL";
  onboarding_complete: boolean;
  team_id?: string;
  team_role?: string;
  org_role?: string;
  organization_id?: string;
  is_admin?: boolean;
  is_trial?: boolean;
  trial_status?: string;
  trial_expires_at?: string;
  redirect_url?: string;
  permissions?: string[];
}

interface AuthContextValue {
  user:     AuthUser | null;
  /** Always null: tokens live exclusively in HttpOnly cookies (Wave 6). Kept for API compatibility. */
  token:    string | null;
  loading:  boolean;
  /**
   * Whether the plan answer is known. "failed" means /auth/me did not answer, which is
   * not the same as the server refusing: a gate must never turn it into a paywall.
   */
  entitlement: EntitlementState;
  /**
   * What the last entitlement check actually said, when it said anything.
   *
   * `entitlement === "failed"` covers two different things - the server answered "no session"
   * for a tab that held one, and the check never came back at all - and a page cannot say which
   * from the state alone. The handling page printed "the access check did not come back" over a
   * 401, which is a false statement about the check rather than a missing one. This carries the
   * outcome so copy can be branched on it. Null until a check has run.
   *
   * THIS IS AN OUTCOME LABEL, NOT A DECISION. It is derived from what the check already computed
   * and is for wording only. Nothing that gates access, sets a plan or writes a session may read
   * it: the moment anything does, it becomes a second source of truth for entitlement.
   */
  entitlementOutcome: "profile" | "anonymous" | "session-expired" | "unanswered" | null;
  /** Re-run the entitlement check after it failed. */
  retryEntitlement: () => Promise<void>;
  sessionExpired: boolean;
  /**
   * Increments each time a session is established: a successful sign-in, or an /auth/me
   * that answered with a profile. A page holding an ended-session state reads it and
   * clears that state when it changes, so a successful re-auth is reflected at the moment
   * it succeeds instead of at the next completed run.
   */
  sessionRestoredAt: number;
  login:    (email: string, password: string) => Promise<AuthUser>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout:   () => void;
  authHeader: () => Record<string, string>;
  fetchWithAuth: (url: string, options?: RequestInit) => Promise<Response>;
  can:      (permission: string) => boolean;
  refreshSession: (force?: boolean) => Promise<AuthUser | null>;
  dismissReAuth: () => void;
}

/** The route the modal is sitting on. Empty during server rendering, which never opens it. */
function currentPath(): string {
  return typeof window === "undefined" ? "" : window.location.pathname;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

let mePromise: Promise<AuthUser | null> | null = null;
let cachedUser: AuthUser | null = null;
let lastFetchTime = 0;
const CACHE_TTL_MS = 10000; // 10s session cache prevents repeated navigation hits

/** Wave 6: purge any legacy token material left in web storage by older builds. */
function purgeLegacyStorage() {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem("sl_token");
    localStorage.removeItem("sl_refresh_token");
    localStorage.removeItem("sl_user");
    sessionStorage.removeItem("sl_token");
    sessionStorage.removeItem("sl_refresh_token");
  } catch {}
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user,    setUser]    = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);
  // A counter, not a clock: two restores in the same millisecond are still two events, and
  // a page compares it against the value that was current when its problem was raised.
  const [sessionRestoredAt, setSessionRestoredAt] = useState(0);
  const markSessionRestored = useCallback(() => setSessionRestoredAt((n) => n + 1), []);
  const [entitlement, setEntitlement] = useState<EntitlementState>("loading");
  const [entitlementOutcome, setEntitlementOutcome] = useState<
    "profile" | "anonymous" | "session-expired" | "unanswered" | null
  >(null);
  const didInitRef = useRef(false);
  // True once this tab has held an authenticated session. Anonymous visitors on
  // public pages must never see "Session expired".
  const hadSessionRef = useRef(false);

  const fetchMe = useCallback(async (force = false): Promise<AuthUser | null> => {
    // A deliberate sign-out is in effect: no new check, and no refresh that could
    // re-set the cookies the sign-out is clearing.
    if (isSigningOut()) return null;
    if (!force && cachedUser && Date.now() - lastFetchTime < CACHE_TTL_MS) {
      setEntitlement("ready");
      return cachedUser;
    }
    if (mePromise) {
      return mePromise;
    }

    mePromise = (async () => {
      try {
        // Cookie-only auth: the HttpOnly sl_token cookie is sent automatically.
        const outcome = await checkEntitlement(hadSessionRef.current, fetch, resolveApiUrl("/auth/me"));
        setEntitlementOutcome(outcome.kind);
        switch (outcome.kind) {
          case "profile": {
            // A check that started before a deliberate sign-out must not resurrect the
            // session after the state was cleared.
            if (!mayApplyProfile(isSigningOut())) return null;
            const data = outcome.profile;
            const userObj = { ...data, plan: data.plan ?? "FREE" } as AuthUser;
            cachedUser = userObj;
            lastFetchTime = Date.now();
            hadSessionRef.current = true;
            setEntitlement("ready");
            setUser(userObj);
            markSessionRestored();
            return userObj;
          }
          case "anonymous":
            // The server answered: this visitor has no session and never had one here.
            // A signed-out visitor may see plan pages; the gate reads this as an answer.
            cachedUser = null;
            setEntitlement("ready");
            setUser(null);
            return null;
          case "session-expired":
            // A held session is gone and the refresh cookie could not bring it back.
            // That is a session problem, never a plan problem: open the re-auth gate and
            // keep the entitlement unknown, so the gate behind the modal stays on its
            // retry state and an entitled account never sees PRO REQUIRED. Guarded like
            // every other setSessionExpired: a logout that landed mid-check leaves this
            // tab anonymous, and anonymous visitors never see "Session expired".
            if (shouldOpenExpiryModal("session-expired", hadSessionRef.current, isSigningOut(), currentPath())) {
              setSessionExpired(true);
            }
            setEntitlement("failed");
            return cachedUser;
          case "unanswered":
            // The check itself did not come back: a 5xx, a proxy error, a dropped
            // connection. Not a refusal. A gate shows a retry, never a paywall.
            console.warn("Auth check did not come back");
            setEntitlement("failed");
            return cachedUser;
        }
      } catch (err) {
        // Whatever went wrong, the entitlement must not stay "loading": that is the
        // endless "Verifying workspace access..." with no way back in. Unknown plus a
        // retry/sign-in prompt is the honest state.
        console.warn("Auth check threw", err);
        setEntitlement("failed");
        return cachedUser;
      } finally {
        mePromise = null;
      }
    })();

    return mePromise;
  }, [markSessionRestored]);

  const retryEntitlement = useCallback(async () => {
    setEntitlement("loading");
    try {
      await fetchMe(true);
    } finally {
      setLoading(false);
    }
  }, [fetchMe]);

  // A page loaded with a dead cookie never held a session *in this tab*, but the browser
  // did: the readable sl_authed / csrf_token cookies are written on login and deleted on
  // logout. Without that evidence a revoked session on load looked exactly like a
  // first-time visitor, so the re-auth gate never opened and the solver 401 fell through
  // to a generic failure card. Declared before the first fetch so the flag is set in time.
  useEffect(() => {
    if (hasSessionHint()) hadSessionRef.current = true;
  }, []);

  // Restore session from cookies on mount (once) and purge legacy localStorage tokens
  useEffect(() => {
    if (didInitRef.current) return;
    didInitRef.current = true;
    purgeLegacyStorage();
    fetchMe(false).finally(() => setLoading(false));
  }, [fetchMe]);

  const login = useCallback(async (email: string, password: string): Promise<AuthUser> => {
    // The round trip lives in lib/authLogin so it can be tested without the provider, and it
    // resolves only with a body that proves a session. A 2xx with no user in it used to close
    // the session-expired modal while signing nobody in: the modal closes on a resolved login,
    // so a resolved login has to mean a session.
    const userObj = (await loginWithPassword(
      email,
      password,
      resolveApiUrl("/auth/login"),
      resolveApiUrl("/auth/me")
    )) as AuthUser;
    cachedUser = userObj;
    lastFetchTime = Date.now();
    hadSessionRef.current = true;
    beginSession();
    setEntitlement("ready");
    setUser(userObj);
    setSessionExpired(false);
    markSessionRestored();
    return userObj;
  }, [markSessionRestored]);

  const register = useCallback(async (email: string, password: string, name: string) => {
    const res = await fetch(resolveApiUrl("/auth/register"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email, password, name }),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      // The API names each failing field and says why; the register page renders each
      // sentence under its own box instead of one banner. A refusal that is not about
      // a field (taken email, rate limit) keeps its own sentence for the banner.
      throw registerErrorFromResponse(res.status, body);
    }
    // Cookies set by server; hydrate the profile via /auth/me.
    cachedUser = null;
    beginSession();
    setSessionExpired(false);
    // Hydrate in the background, do not block on it. The account exists as soon as
    // /auth/register answered 201, and the caller's next job is to leave the sign-up page.
    // Awaiting a second round trip here left a new account staring at the same empty form
    // while the profile request was slow: on the live build a cold backend held the URL at
    // /auth/register for the whole six seconds the audit watched, so the first-time buyer
    // pressed Create Account again.
    void fetchMe(true);
  }, [fetchMe]);

  const logout = useCallback(async () => {
    // A deliberate sign-out is not an expiry. Mark it and drop the held-session flag
    // synchronously, before the first await: anything that resolves during the
    // clear-cookie request (its cookies already gone, its refresh already failing) must
    // not open the session-expired modal or bring the session back.
    beginSignOut();
    hadSessionRef.current = false;
    cachedUser = null;
    lastFetchTime = 0;
    setSessionExpired(false);
    try {
      const res = await fetch(resolveApiUrl("/auth/clear-cookie"), { method: "POST", credentials: "include" });
      if (!res.ok) throw new Error(`clear-cookie answered ${res.status}`);
    } catch {
      // The server could not clear them, so clear what this page can reach. The HttpOnly
      // pair will die with the session anyway; the readable pair is what `hasSessionHint`
      // reads, and leaving it behind is how a deliberate sign-out came back as "your
      // session expired" on the next page load.
      if (typeof document !== "undefined") {
        for (const cookie of hintCookieExpiry()) document.cookie = cookie;
      }
    }
    setEntitlement("ready");
    setUser(null);
    purgeLegacyStorage();
  }, []);

  const getCsrfToken = useCallback((): string => {
    if (typeof document === "undefined") return "";
    const match = document.cookie.match(new RegExp('(^| )csrf_token=([^;]+)'));
    return match ? match[2] : "";
  }, []);

  const authHeader = useCallback((): Record<string, string> => {
    // Cookie-only auth: no Authorization bearer. The session cookie travels with
    // credentials: "include"; only the CSRF double-submit header is needed.
    return { "X-CSRF-Token": getCsrfToken() };
  }, [getCsrfToken]);

  const can = useCallback((permission: string): boolean => {
    if (!user) return false;
    if (user.is_admin) return true;
    const orgRole = user.org_role?.toUpperCase();
    if (orgRole === "ORG_ADMIN" || orgRole === "OWNER") return true;
    const teamRole = user.team_role?.toUpperCase();
    if (teamRole === "OWNER" || teamRole === "ADMIN" || teamRole === "CHIEF_ENGINEER" || teamRole === "LEAD_ENGINEER" || teamRole === "LEAD") {
      if (permission === "setup:approve") return true;
    }
    return user.permissions?.includes(permission) ?? false;
  }, [user]);

  /** Attempt a cookie-based session refresh; resolves true when the session was renewed. */
  // Wave 57: ONE shared in-flight refresh for fetchWithAuth and apiFetch callers. Two separate
  // dedupe slots could send POST /auth/refresh twice with the same cookie; the server rotates the
  // token on the first call, treats the second as a replay, and revokes every session of the user,
  // which opens the "Session expired" modal on a healthy login.
  const tryRefresh = useCallback((): Promise<boolean> => tryRefreshSession(), []);

  const fetchWithAuth = useCallback(async (url: string, options: RequestInit = {}) => {
    const fullUrl = resolveApiUrl(url);
    const headers = { "X-CSRF-Token": getCsrfToken(), ...options.headers };

    // Prevent recursive refresh loops on authentication endpoints
    const isAuthRoute = fullUrl.includes("/auth/login") || fullUrl.includes("/auth/refresh") || fullUrl.includes("/auth/clear-cookie");

    const res = await fetch(fullUrl, { ...options, credentials: "include", headers });
    if (res.status === 401 && !isAuthRoute) {
      const refreshed = await tryRefresh();
      if (refreshed) {
        // The refresh rotated the csrf_token cookie, so the double-submit header must
        // be re-read for the retry; the stale header gets the mutation rejected (401)
        // before it ever reaches the route handler.
        const retryHeaders = { "X-CSRF-Token": getCsrfToken(), ...options.headers };
        return fetch(fullUrl, { ...options, credentials: "include", headers: retryHeaders });
      }
      // Refresh failed: the session is gone. Open the re-auth gate instead of a
      // hard logout so in-progress page state (unsaved inputs) stays mounted. Never for
      // a 401 that landed during a deliberate sign-out.
      if (shouldOpenExpiryModal("session-expired", hadSessionRef.current, isSigningOut(), currentPath())) {
        setSessionExpired(true);
      }
    }
    return res;
  }, [tryRefresh, getCsrfToken]);

  // apiFetch callers (lib/api.ts) signal an unrecoverable 401 via a window event so
  // they open the same re-auth modal as fetchWithAuth callers.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const onExpired = () => {
      if (shouldOpenExpiryModal("session-expired", hadSessionRef.current, isSigningOut(), currentPath())) {
        setSessionExpired(true);
      }
    };
    window.addEventListener("sl:session-expired", onExpired);
    return () => window.removeEventListener("sl:session-expired", onExpired);
  }, []);

  const dismissReAuth = useCallback(() => {
    // User chose to browse signed-out areas; clear the stale profile locally.
    cachedUser = null;
    lastFetchTime = 0;
    hadSessionRef.current = false;
    setUser(null);
    setSessionExpired(false);
  }, []);

  return (
    <AuthContext.Provider value={{ user, token: null, loading, entitlement, entitlementOutcome, retryEntitlement, sessionExpired, sessionRestoredAt, login, register, logout, authHeader, fetchWithAuth, can, refreshSession: fetchMe, dismissReAuth }}>
      {/* The page behind the modal is not a second way to sign in: while the modal is open it is
          hidden, inert and out of the accessibility tree, so the modal holds the only credential
          form a reader can reach. */}
      <ReAuthGate hidden={sessionExpired}>{children}</ReAuthGate>
      {sessionExpired && <ReAuthModal />}
    </AuthContext.Provider>
  );
}

/**
 * Wave 6: clean re-auth gate. Rendered alongside (not instead of) the page tree,
 * so unsaved workspace inputs stay mounted while the user signs back in.
 */
function ReAuthModal() {
  const { user, login, logout } = useAuth();
  const [password, setPassword] = useState("");
  const [typedEmail, setTypedEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // When the profile has no email (e.g. the session is already gone), the field
  // must be editable so the user is never trapped in a read-only blank modal.
  const emailLocked = Boolean(user?.email);
  const emailValue = emailLocked ? (user?.email as string) : typedEmail;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const refusal = reAuthSubmitError(emailValue, password);
    if (refusal) {
      // Silence here is what made this look broken. The sentence above the button asks for a
      // password, the email box is empty once the session is gone, and this handler used to
      // return without a word: the reader pressed a live button and nothing happened.
      setError(refusal);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(emailValue.trim(), password);
      // login() clears sessionExpired. On a work page the page stays exactly where it was,
      // because the point of the modal is that unsaved inputs survive. On an auth route there
      // is no work to keep, so a signed-in reader is sent on rather than left on the form.
      const target = reAuthSuccessTarget(
        currentPath(),
        typeof window === "undefined" ? "" : window.location.search
      );
      if (target) window.location.assign(target);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Session expired"
      style={{
        position: "fixed", inset: 0, zIndex: 9999,
        background: "rgba(0,0,0,0.6)", display: "flex",
        alignItems: "center", justifyContent: "center",
      }}
    >
      <form
        onSubmit={submit}
        style={{
          background: "#111827", color: "#e5e7eb", borderRadius: 12,
          padding: 24, width: 360, maxWidth: "90vw",
          boxShadow: "0 20px 50px rgba(0,0,0,0.5)",
        }}
      >
        <h2 style={{ margin: "0 0 8px", fontSize: 18 }}>Session expired</h2>
        <p style={{ margin: "0 0 16px", fontSize: 14, color: "#9ca3af" }}>
          Your work is still here. Re-enter your email and password to continue where you left off.
        </p>
        <label style={{ display: "block", fontSize: 13, marginBottom: 12 }}>
          <span style={{ display: "block", marginBottom: 4 }}>Email</span>
          <input
            id="reauth-email"
            type="email"
            value={emailValue}
            readOnly={emailLocked}
            onChange={(ev) => setTypedEmail(ev.target.value)}
            autoComplete="username"
            style={{ width: "100%", padding: 8, borderRadius: 6, border: "1px solid #374151", background: "#1f2937", color: emailLocked ? "#9ca3af" : "#e5e7eb" }}
          />
        </label>
        <label style={{ display: "block", fontSize: 13, marginBottom: 12 }}>
          <span style={{ display: "block", marginBottom: 4 }}>Password</span>
          <input
            id="reauth-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoFocus
            required
            style={{ width: "100%", padding: 8, borderRadius: 6, border: "1px solid #374151", background: "#1f2937", color: "#e5e7eb" }}
          />
        </label>
        {error && <p role="alert" style={{ color: "#f87171", fontSize: 13, margin: "0 0 12px" }}>{error}</p>}
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button
            type="button"
            onClick={() => logout()}
            style={{ padding: "8px 14px", borderRadius: 6, border: "1px solid #374151", background: "transparent", color: "#9ca3af", cursor: "pointer" }}
          >
            Sign out
          </button>
          <button
            type="submit"
            disabled={busy || !password}
            style={{ padding: "8px 14px", borderRadius: 6, border: "none", background: "#2563eb", color: "#fff", cursor: "pointer", opacity: busy ? 0.6 : 1 }}
          >
            {busy ? "Signing in..." : "Continue"}
          </button>
        </div>
      </form>
    </div>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within <AuthProvider>");
  return ctx;
}

/** Returns true if the user has at least the required plan. */
export function usePlanGate(required: "FREE" | "PRO" | "ENTERPRISE"): boolean {
  const { user } = useAuth();
  const userLevel = getUserPlanLevel(user);
  return userLevel >= (PLAN_LEVELS[required] ?? 0);
}
