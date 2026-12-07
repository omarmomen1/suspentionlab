/**
 * The shape every failed API call keeps: the sentence a person reads, plus the server's
 * own status, problem type, stable code and request_id.
 *
 * Why this exists: callers kept only a message string, so a 401 from an ended session
 * reached the solver error panel looking exactly like a numerical divergence, and the
 * panel invented the reference it displayed ("req-" + random) because the real
 * request_id had been thrown away. A reference that matches nothing in the API log is
 * worse than no reference, so nothing here is ever synthesised.
 */

export interface ApiProblem {
  message: string;
  status?: number;
  type?: string;
  code?: string;
  requestId?: string;
  /** The request never reached the server. No status exists, because nothing answered. */
  network?: boolean;
}

/** Shared wording: a 401 is a session problem, never a solver problem. */
export const SESSION_ENDED_MESSAGE =
  "Your session has ended. Sign in again, then run the simulation.";

/** Codes the API uses when it refused the credentials themselves (see backend security/auth.py). */
const SESSION_CODES = new Set([
  "auth_required",
  "invalid_api_key",
  "token_invalid",
  "token_expired",
  "token_revoked",
  "http_401",
]);

function codeFromType(type: unknown): string | undefined {
  if (typeof type !== "string") return undefined;
  const tail = type.split("/").filter(Boolean).pop();
  return tail || undefined;
}

/** Builds the problem from a response and its already-parsed body (null when it was not JSON). */
export function problemFromResponse(
  res: { status: number },
  body: unknown,
  fallback: string,
): ApiProblem {
  const b: Record<string, unknown> =
    body && typeof body === "object" ? (body as Record<string, unknown>) : {};
  const detail = typeof b.detail === "string" ? b.detail : undefined;
  const message = typeof b.message === "string" ? b.message : detail ?? fallback;
  const type = typeof b.type === "string" ? b.type : undefined;
  const requestId = typeof b.request_id === "string" ? b.request_id : undefined;
  const code = typeof b.code === "string" ? b.code : codeFromType(type);
  return { message, status: res.status, type, code, requestId };
}

/**
 * Reads a failure that arrived as a thrown value. lib/api.ts apiJson throws
 * `API <status> <statusText>: <problem+json>`, so the status and body are recovered
 * from that string instead of being lost.
 */
export function problemFromThrown(err: unknown, fallback: string): ApiProblem {
  const raw = err instanceof Error ? err.message : typeof err === "string" ? err : "";
  const m = /^API\s+(\d{3})\b[^:]*:\s*([\s\S]*)$/.exec(raw.trim());
  if (!m) {
    const bare = /^API\s+(\d{3})\b/.exec(raw.trim());
    return bare ? { message: raw, status: Number(bare[1]) } : { message: raw || fallback };
  }
  const status = Number(m[1]);
  const rest = m[2].trim();
  if (rest.startsWith("{")) {
    try {
      return problemFromResponse({ status }, JSON.parse(rest), fallback);
    } catch {
      /* body was not JSON after all */
    }
  }
  return { message: raw || fallback, status };
}

/** Normalises whatever a page stored (string, problem object, or unknown thrown value). */
export function asProblem(value: unknown): ApiProblem | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "string") return value ? { message: value } : null;
  if (typeof value === "object") {
    const v = value as Record<string, unknown>;
    if (typeof v.message === "string") {
      return {
        message: v.message,
        status: typeof v.status === "number" ? v.status : undefined,
        type: typeof v.type === "string" ? v.type : undefined,
        code: typeof v.code === "string" ? v.code : undefined,
        requestId: typeof v.requestId === "string" ? v.requestId : undefined,
        network: v.network === true ? true : undefined,
      };
    }
  }
  return { message: String(value) };
}

/** Wording for a request that never got an answer. Nothing was simulated. */
export const NETWORK_FAILURE_MESSAGE =
  "The server could not be reached, so no result came back. Check your connection and retry.";

/**
 * What a retry costs, in the only place the customer will ever read it.
 *
 * A dropped connection hides two different facts behind one symptom: the request
 * may never have left the browser, or it may have reached the API and run. The
 * page cannot tell which, so this says both cases and claims neither.
 */
export const NETWORK_CHARGE_NOTE =
  "If this request reached the server it is charged as the run it was and a retry is a second run; if it never arrived, the retry is the first run charged.";

/**
 * Whether a thrown value means "the request never reached the server" rather than
 * "the server answered with a failure". fetch rejects with a TypeError whose message
 * differs per browser ("Failed to fetch", "Load failed", "NetworkError when attempting
 * to fetch resource"); node says "fetch failed". An AbortError is a deliberate cancel,
 * not a network failure.
 */
export function isNetworkFailure(err: unknown): boolean {
  if (!err || typeof err !== "object") return false;
  const name = String((err as { name?: unknown }).name ?? "");
  const message = String((err as { message?: unknown }).message ?? "");
  if (name === "AbortError") return false;
  // A problem built by networkProblem() carries the fact directly: its message is the
  // customer-facing sentence, which matches none of the browser strings below.
  if ((err as { network?: unknown }).network === true) return true;
  if (name === "NetworkError") return true;
  return /failed to fetch|load failed|fetch failed|network ?error|network request failed|connection (refused|reset)/i.test(message);
}

/**
 * A 5xx with no API problem document. The API always answers a real failure with
 * problem+json carrying a request id and a code; a bare 5xx came from something in
 * between (a proxy, a dead upstream, a cold start), so the solver never answered.
 */
export function isUnansweredProblem(
  p: { status?: number; requestId?: string; code?: string; network?: boolean } | null | undefined,
): boolean {
  if (!p) return false;
  if (p.network === true) return true;
  return typeof p.status === "number" && p.status >= 500 && !p.requestId && !p.code;
}

/**
 * The sentence a customer reads in a toast for a run that never happened. The API's own
 * message is written for whoever is holding the logs ("Provide a Bearer token or an
 * X-API-Key header"), so those three cases get plain words instead. Anything else keeps
 * the server's sentence: a real refusal may name a parameter the person must fix.
 */
export function plainRunFailure(p: { message?: string; status?: number; requestId?: string; code?: string; network?: boolean } | null | undefined): string | null {
  if (!p) return null;
  if (isSessionProblem(p)) return SESSION_ENDED_MESSAGE;
  if (isAccessProblem(p)) return "This account does not have access to this run.";
  if (isUnansweredProblem(p)) return NETWORK_FAILURE_MESSAGE;
  return null;
}

/** The problem for a request that never got an answer: no status, no reference, no solver. */
export function networkProblem(message: string = NETWORK_FAILURE_MESSAGE): ApiProblem {
  return { message, network: true };
}

/** A 401, or a credential-rejection code with no status, is a session problem. */
export function isSessionProblem(
  p: { status?: number; code?: string } | null | undefined,
): boolean {
  if (!p) return false;
  if (p.status === 401) return true;
  return p.status === undefined && typeof p.code === "string" && SESSION_CODES.has(p.code);
}

/** A 403 is an entitlement or permission answer about an account that IS signed in. */
export function isAccessProblem(p: { status?: number } | null | undefined): boolean {
  return p?.status === 403;
}
