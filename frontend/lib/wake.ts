/**
 * lib/wake.ts — the waking-up state: what the studio can honestly say while the
 * solver service is starting.
 *
 * Both Render services run on the free plan, which spins an instance down after
 * 15 minutes without traffic. A visitor arriving after a quiet spell waits for
 * two boots in series: the studio, then the API behind it. Render's own
 * documentation says inactivity can delay a request by 50 seconds or more, and
 * this studio proxies /api/* to that API, so the page can sit on nothing for over
 * a minute with no way to tell a cold start from a hang.
 *
 * This module is the part that can be tested without a browser: how the service
 * is probed, and the words a visitor reads at each stage. One rule runs through
 * all of it: the studio only says what it has measured. Until the service
 * answers it is starting, never ready; a wait is never described as a failure,
 * because nothing here has evidence of one.
 *
 * The probe is deliberately separate from the app's own requests. /api/wake asks
 * the API's /health with a short deadline, so a cold start is detected in about
 * two seconds instead of the browser discovering it through a hung solve.
 */

/** How long the studio's probe waits for the API before calling it "not answering yet". */
export const WAKE_PROBE_TIMEOUT_MS = 2500;

/** The browser's deadline for the studio's own /api/wake answer (server probe + render). */
export const WAKE_CLIENT_TIMEOUT_MS = 6000;

/** How often the page asks again while the service is starting. */
export const WAKE_POLL_INTERVAL_MS = 3000;

/** How long the resolved state stays on screen before the page is revealed. */
export const WAKE_REVEAL_MS = 900;

/** After this long, the panel says the wait is longer than a cold start usually takes. */
export const WAKE_SLOW_AFTER_SECONDS = 75;

/** After this long, the panel offers the status page instead of only the clock. */
export const WAKE_STALLED_AFTER_SECONDS = 180;

/** Fired once, on window, when the service first answers. Pages listen to re-run loads. */
export const API_AWAKE_EVENT = "sl:api-awake";

export type WakeState = "awake" | "starting";

export interface WakeProbe {
  /**
   * "awake" means the service answered — any status counts. A 500 is the API's own
   * error and the app handles it as one; it is not a cold start, and this panel must
   * not hide it behind a "starting" screen.
   */
  state: WakeState;
  /** The status the service answered with, or null when nothing answered. */
  httpStatus: number | null;
  /** How long the answer took, in milliseconds; null when nothing answered. */
  answeredMs: number | null;
  /** Measured detail for the operator and for /health output. Never shown as an error. */
  detail: string;
}

type ProbeOptions = {
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  now?: () => number;
};

/**
 * Ask the API whether it is up yet.
 *
 * A held connection, a refused connection or a DNS miss all mean the same thing to
 * a visitor: the service has not answered. They are one state here ("starting"),
 * because the page cannot tell a boot from a fault and must not pretend to.
 */
export async function probeWake(origin: string, options: ProbeOptions = {}): Promise<WakeProbe> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? WAKE_PROBE_TIMEOUT_MS;
  const now = options.now ?? Date.now;

  if (!origin) {
    return { state: "starting", httpStatus: null, answeredMs: null, detail: "no backend origin configured" };
  }

  const started = now();
  try {
    // fetchImpl, not the app's apiFetch(): this is a server-side probe of the API's
    // own /health on an absolute origin, and apiFetch() would rewrite it through
    // NEXT_PUBLIC_API_URL and attach a visitor's credentials this must not carry.
    const res = await fetchImpl(`${origin}/health`, {
      signal: AbortSignal.timeout(timeoutMs),
      cache: "no-store",
      headers: { accept: "application/json" },
    });
    const answeredMs = now() - started;
    // The body is not needed: headers are the answer, and leaving it unread would
    // hold the connection open on a service that has just come back.
    try {
      await res.body?.cancel();
    } catch {
      /* a body that cannot be cancelled is not a reason to call the service asleep */
    }
    return {
      state: "awake",
      httpStatus: res.status,
      answeredMs,
      detail: `answered HTTP ${res.status} in ${answeredMs} ms`,
    };
  } catch (error) {
    const name = error && typeof error === "object" ? String((error as { name?: unknown }).name ?? "") : "";
    const detail =
      name === "TimeoutError" || name === "AbortError"
        ? `no answer within ${timeoutMs} ms`
        : error instanceof Error
          ? error.message
          : "no answer";
    return { state: "starting", httpStatus: null, answeredMs: null, detail };
  }
}

/** How many unanswered questions of our own endpoint before the page stops gating. */
export const MAX_WAKE_PROBE_FAILURES = 2;

/**
 * The longest the panel may hold the page. A probe that keeps answering "not yet" is
 * not proof that the service is coming back: a backend that is up but never reports
 * awake, or a probe aimed at the wrong service, would otherwise hold a visitor
 * forever. At this point the panel leaves without claiming the service is ready, and
 * the page underneath shows whatever is actually true.
 */
export const WAKE_HOLD_LIMIT_SECONDS = 240;

/** True once the panel has held the page as long as it is allowed to. */
export function wakeHoldExpired(elapsedSeconds: number): boolean {
  return elapsedSeconds >= WAKE_HOLD_LIMIT_SECONDS;
}

/**
 * What one answer from /api/wake means for the page.
 *
 * The endpoint exists to say whether the service answered, so its own failure must
 * not be read as one: a missing route, a refusing route, or a route that keeps
 * failing settles on "awake" after MAX_WAKE_PROBE_FAILURES tries. Holding the app
 * behind a waking screen because our own probe is broken would be the same bug in
 * the other direction.
 */
export function wakeReading(input: {
  /** HTTP status of /api/wake; null when the request never got an answer. */
  status: number | null;
  /** Parsed body, when there was one. */
  body: unknown;
  /** How many previous tries already went unanswered. */
  failuresBefore: number;
}): { state: WakeState; failures: number; answeredMs: number | null } {
  const { status, body, failuresBefore } = input;
  const failed = Math.max(0, failuresBefore) + 1;

  if (status === null) {
    return { state: failed >= MAX_WAKE_PROBE_FAILURES ? "awake" : "starting", failures: failed, answeredMs: null };
  }
  if (status === 404) {
    // This deploy has no /api/wake: the studio cannot say anything, so it does not gate.
    return { state: "awake", failures: failed, answeredMs: null };
  }
  if (status < 200 || status >= 300) {
    return { state: failed >= MAX_WAKE_PROBE_FAILURES ? "awake" : "starting", failures: failed, answeredMs: null };
  }

  const record = body && typeof body === "object" ? (body as Record<string, unknown>) : {};
  const answeredMs = typeof record.answered_ms === "number" ? record.answered_ms : null;
  if (record.state === "awake") {
    return { state: "awake", failures: 0, answeredMs };
  }
  return { state: "starting", failures: 0, answeredMs: null };
}

/** The three steps the panel lists. Only the first is a claim about work already done. */
export type WakeStageId = "studio" | "service" | "open";

export const WAKE_STAGE_LABEL: Record<WakeStageId, string> = {
  studio: "Studio loaded",
  service: "Solver service",
  open: "Opening the studio",
};

export type WakeStageStatus = "done" | "active" | "waiting";

export interface WakeStage {
  id: WakeStageId;
  label: string;
  status: WakeStageStatus;
  /** The measured line under a stage, when there is one. */
  detail?: string;
}

/**
 * The steps, from what has actually happened. "Studio loaded" is true by the time
 * this renders: the page carrying it came from the studio. "Solver service" stays
 * active until the service answers. "Opening the studio" cannot start before that,
 * so it waits.
 */
export function wakeStages(awake: boolean, elapsedSeconds: number, answeredMs: number | null): WakeStage[] {
  return [
    { id: "studio", label: WAKE_STAGE_LABEL.studio, status: "done" },
    {
      id: "service",
      label: WAKE_STAGE_LABEL.service,
      status: awake ? "done" : "active",
      detail: wakeServiceDetail(awake, elapsedSeconds, answeredMs),
    },
    { id: "open", label: WAKE_STAGE_LABEL.open, status: awake ? "active" : "waiting" },
  ];
}

/** "no answer yet · 0:12" while waiting, "answered in 47.2 s" once it has. */
export function wakeServiceDetail(awake: boolean, elapsedSeconds: number, answeredMs: number | null): string {
  if (awake) {
    const seconds = answeredMs == null ? null : answeredMs / 1000;
    return seconds == null ? "answered" : `answered in ${seconds.toFixed(1)} s`;
  }
  return `no answer yet · ${formatWakeClock(elapsedSeconds)}`;
}

/** m:ss, so a long wait is visibly long. */
export function formatWakeClock(totalSeconds: number): string {
  const whole = Number.isFinite(totalSeconds) ? Math.max(0, Math.floor(totalSeconds)) : 0;
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function wakeHeadline(awake: boolean): string {
  return awake ? "The solver service is ready" : "Starting the solver service";
}

/**
 * The sentence under the headline. It says what the app does and how long it
 * takes, and makes no claim about the cause: the studio knows the service has not
 * answered, not why.
 */
export function wakeBody(awake: boolean): string {
  if (awake) return "Opening the studio. This takes a moment.";
  return (
    "The simulation service sleeps when nobody is using it. Waking it can take about a minute. " +
    "This page keeps trying on its own, so there is nothing to do but wait."
  );
}

/**
 * A line for a wait that has outlasted a normal cold start. It still does not
 * claim a failure: it names the wait and, after the longer threshold, points at
 * the page that measures the service.
 */
export function wakeSlowNote(elapsedSeconds: number): string | null {
  if (!Number.isFinite(elapsedSeconds)) return null;
  if (elapsedSeconds >= WAKE_STALLED_AFTER_SECONDS) {
    return "This is longer than a cold start normally takes. The page keeps trying; the service status page shows what this browser can see right now.";
  }
  if (elapsedSeconds >= WAKE_SLOW_AFTER_SECONDS) {
    return "Still waking. A cold start usually finishes inside a minute; this one is taking longer.";
  }
  return null;
}

/** The status page is offered only once the wait is no longer a normal cold start. */
export function wakeShowsStatusLink(elapsedSeconds: number): boolean {
  return Number.isFinite(elapsedSeconds) && elapsedSeconds >= WAKE_STALLED_AFTER_SECONDS;
}

/**
 * Whether a route is covered by the waking state.
 *
 * Marketing and legal pages do not need the API to be useful, so they never wait
 * behind it. /status is the page that measures the service: it must always render,
 * or the one surface that reports a fault would itself be hidden by the fault.
 */
/**
 * Paths the panel never covers. /status is the page that measures the service: it
 * must always render, or the one surface that reports a fault would itself be hidden
 * by the fault. /auth is the same argument and a stronger one: a panel that stops a
 * visitor reaching the sign-in form stops them using the app at all.
 */
const UNGATED_PREFIXES = ["/pricing", "/legal", "/docs", "/status", "/health", "/ready", "/auth"];

export function isWakeGated(pathname: string | null | undefined): boolean {
  const path = typeof pathname === "string" ? pathname : "";
  if (!path || path === "/") return false;
  return !UNGATED_PREFIXES.some((prefix) => path === prefix || path.startsWith(`${prefix}/`));
}

export type WakeGatePhase = "checking" | "starting" | "awake";

/**
 * A warm visit never sees the gate.
 *
 * The overlay is shown only while the service is known not to be answering, so the
 * first probe's outcome decides it: a probe that succeeds moves the phase straight to
 * "awake" without ever passing through "starting", and the gate renders nothing at all.
 *
 * That is the rule, not an implementation detail. The cost of getting it wrong is a
 * banner telling every healthy visitor the app is broken, which is worse than the
 * broken page it replaced.
 */
export function wakeGateVisible(input: { gated: boolean; phase: WakeGatePhase }): boolean {
  return input.gated && input.phase === "starting";
}
