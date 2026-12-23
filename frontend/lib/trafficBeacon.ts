/**
 * lib/trafficBeacon.ts
 * ====================
 * First-party page-view reporting for the admin traffic page.
 *
 * What it sends: the path, the ?ref= tag the link carried, the referring host,
 * and a random id this tab keeps in sessionStorage. What it never sends: an
 * address, a cookie, a user id, or anything from a page's content.
 *
 * The telemetry page is excluded by name. Its whole argument is that the
 * uploaded file never leaves the browser, and that argument is worth more than
 * a page-view count.
 */

/** Paths the beacon never reports. The API refuses them too, so the two agree. */
export const EXCLUDED_PATH_PREFIXES = ["/telemetry", "/admin", "/api", "/_next"] as const;

const SESSION_KEY = "sl_tab_id";

/** True when an arrival at this path is counted. */
export function shouldTrackPath(pathname: string): boolean {
  if (!pathname || !pathname.startsWith("/")) return false;
  const normalised = pathname.length > 1 ? pathname.replace(/\/+$/, "") : "/";
  return !EXCLUDED_PATH_PREFIXES.some(
    (prefix) => normalised === prefix || normalised.startsWith(`${prefix}/`),
  );
}

/**
 * The ?ref= tag, reduced to the same token the API stores.
 * Returns null when there is no tag; a malformed tag is not an error, it just
 * means the arrival is counted as untagged.
 */
export function readSourceTag(search: string): string | null {
  if (!search) return null;
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  const raw = params.get("ref");
  if (!raw) return null;
  const token = raw.trim().toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^[-._]+|[-._]+$/g, "");
  return token ? token.slice(0, 64) : null;
}

/** Host of the referring page, or null when it was us or there was none. */
export function externalReferrerHost(referrer: string, selfHost: string): string | null {
  if (!referrer) return null;
  let host: string;
  try {
    host = new URL(referrer).hostname.toLowerCase();
  } catch {
    return null;
  }
  if (!host || host === (selfHost || "").toLowerCase()) return null;
  return host.slice(0, 255);
}

/**
 * A random id for this tab, kept in sessionStorage so it dies with the tab.
 * Not a cookie, not localStorage, and never sent raw: the API stores only a
 * hash that rotates at UTC midnight.
 */
export function getOrCreateSessionId(storage: Storage | undefined): string | null {
  if (!storage) return null;
  try {
    const existing = storage.getItem(SESSION_KEY);
    if (existing) return existing;
    const bytes = new Uint8Array(16);
    if (typeof crypto !== "undefined" && crypto.getRandomValues) {
      crypto.getRandomValues(bytes);
    } else {
      for (let i = 0; i < bytes.length; i += 1) bytes[i] = Math.floor(Math.random() * 256);
    }
    const id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    storage.setItem(SESSION_KEY, id);
    return id;
  } catch {
    // Private mode or storage disabled: the arrival is still counted, just
    // without a session.
    return null;
  }
}

export interface PageViewPayload {
  path: string;
  source: string | null;
  referrer_host: string | null;
  session: string | null;
}

export function buildPageViewPayload(args: {
  pathname: string;
  search: string;
  referrer: string;
  selfHost: string;
  sessionId: string | null;
}): PageViewPayload {
  const path = args.pathname.length > 1 ? args.pathname.replace(/\/+$/, "") : "/";
  return {
    path,
    source: readSourceTag(args.search),
    referrer_host: externalReferrerHost(args.referrer, args.selfHost),
    session: args.sessionId,
  };
}

/**
 * Send one page view. sendBeacon is deliberate: it survives the navigation that
 * often follows a click, and it cannot delay or break the page. Browsers without
 * it are not counted, which the dashboard says.
 */
export function sendPageView(payload: PageViewPayload, endpoint = "/api/v1/traffic/pageview"): boolean {
  if (typeof navigator === "undefined" || typeof navigator.sendBeacon !== "function") return false;
  try {
    const body = new Blob([JSON.stringify(payload)], { type: "application/json" });
    return navigator.sendBeacon(endpoint, body);
  } catch {
    return false;
  }
}
