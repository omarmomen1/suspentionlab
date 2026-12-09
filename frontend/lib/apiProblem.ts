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
  /** A 403 that is the trial's own budget, not an access or session refusal. */
  trialBudget?: TrialBudget;
  /** The server's own detail document, kept as sent so a reader can quote its counts. */
  detail?: unknown;
}

/**
 * What a trial refusal actually says, read from the API's own detail document.
 *
 * `TrialLimitExceededException` answers 403 with a detail object carrying the limit that
 * was hit and the counts behind it. The page used to read only a string detail, so the
 * object was dropped and the refusal fell through to the generic 403 branch: "This
 * account does not have access to this run" plus "Sign in again", on an account that was
 * signed in fine and whose trial budget was simply spent. Signing in again cannot add
 * runs, so that was the one instruction that could not help.
 */
export interface TrialBudget {
  /** "SIMULATION_LIMIT" when the runs are spent, "TRIAL_EXPIRED" when the days are. */
  limitType: string;
  /** The server's own sentence, or one built from its counts when it sent none. */
  message: string;
  used?: number;
  limit?: number;
  remaining?: number;
  expired: boolean;
}

function countOf(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

/** Reads a trial refusal out of a 403 body's detail. Null for every other refusal. */
export function trialBudgetFrom(status: number | undefined, detail: unknown): TrialBudget | null {
  if (status !== 403 || !detail || typeof detail !== "object") return null;
  const doc = detail as Record<string, unknown>;
  if (doc.error !== "TRIAL_LIMIT_EXCEEDED") return null;
  const usage = (doc.current_usage && typeof doc.current_usage === "object"
    ? doc.current_usage
    : {}) as Record<string, unknown>;
  const limitType = typeof doc.limit_type === "string" ? doc.limit_type : "TRIAL_LIMIT_EXCEEDED";
  const used = countOf(usage.simulation_run_count);
  const limit = countOf(usage.simulation_run_limit);
  const remaining =
    countOf(usage.simulations_remaining) ??
    (used !== undefined && limit !== undefined ? Math.max(0, limit - used) : undefined);
  const expired = limitType === "TRIAL_EXPIRED" || usage.is_expired === true;
  const counts = used !== undefined && limit !== undefined ? ` (${used}/${limit} runs used)` : "";
  const message =
    typeof doc.message === "string" && doc.message
      ? doc.message
      : expired
        ? "Your 7-day evaluation period has ended."
        : `Your trial has used all of its solver runs${counts}.`;
  return { limitType, message, used, limit, remaining, expired };
}

/** True when the refusal is the trial's own budget rather than an access or session fault. */
export function isTrialBudgetProblem(
  p: { status?: number; trialBudget?: TrialBudget } | null | undefined,
): boolean {
  return Boolean(p?.trialBudget);
}

/** The heading a spent budget gets. Never "no access", never "sign in again". */
export function trialBudgetHeading(budget: TrialBudget): string {
  return budget.expired ? "Your trial has ended" : "Your trial has no runs left";
}

/**
 * What a spent budget says, in full: what ran out, and that signing in does not refill it.
 * The server's sentence comes first because it carries the account's own counts.
 */
export function trialBudgetSentence(budget: TrialBudget): string {
  return `${budget.message} Signing in again will not add runs or time: the evaluation budget belongs to the account.`;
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
  const detailValue = b.detail;
  const detail = typeof detailValue === "string" ? detailValue : undefined;
  // The API answers a structured refusal with a detail OBJECT (problem+json keeps it as
  // sent). Reading only the string form threw away the server's own sentence and every
  // count in it, which is how a spent trial reached the page as an access refusal.
  const detailDoc =
    detailValue && typeof detailValue === "object" ? (detailValue as Record<string, unknown>) : undefined;
  const detailError = typeof detailDoc?.error === "string" ? detailDoc.error : undefined;
  const detailMessage =
    typeof detailDoc?.message === "string" && detailDoc.message ? detailDoc.message : undefined;
  const serverMessage = typeof b.message === "string" && b.message ? b.message : undefined;
  const trialBudget = trialBudgetFrom(res.status, detailValue);
  // The budget's own sentence is the account's answer when the body carried no string
  // message: it is built from the counts the server sent, never from a template alone.
  const message = serverMessage ?? detail ?? detailMessage ?? trialBudget?.message ?? fallback;
  const type = typeof b.type === "string" ? b.type : undefined;
  const requestId = typeof b.request_id === "string" ? b.request_id : undefined;
  // A structured refusal names itself in detail.error ("TRIAL_LIMIT_EXCEEDED"), which is
  // more specific than the problem type's tail ("http_403").
  const code = typeof b.code === "string" ? b.code : detailError ?? codeFromType(type);
  return {
    message,
    status: res.status,
    type,
    code,
    requestId,
    ...(detailValue === undefined ? {} : { detail: detailValue }),
    ...(trialBudget ? { trialBudget } : {}),
  };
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
        detail: v.detail,
        trialBudget:
          v.trialBudget && typeof v.trialBudget === "object" && typeof (v.trialBudget as TrialBudget).message === "string"
            ? (v.trialBudget as TrialBudget)
            : undefined,
      };
    }
  }
  return { message: String(value) };
}

/**
 * Wording for a request that never got an answer.
 *
 * The page cannot tell a server that is still starting up from a connection that
 * dropped, so the sentence says neither. It does not tell the person to check their
 * connection either: on a cold API that sends them looking for a fault in their own
 * network, when the wait is ours.
 */
export const NETWORK_FAILURE_MESSAGE =
  "No result came back from the server. It may still be starting up, so trying again in a few seconds can work.";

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
export function plainRunFailure(p: { message?: string; status?: number; requestId?: string; code?: string; network?: boolean; trialBudget?: TrialBudget } | null | undefined): string | null {
  if (!p) return null;
  if (isSessionProblem(p)) return SESSION_ENDED_MESSAGE;
  if (isTrialBudgetProblem(p)) return p.trialBudget!.message;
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
