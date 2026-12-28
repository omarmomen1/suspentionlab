/**
 * lib/v2/lap14.ts
 *
 * The data layer for the 14-DOF lap page. Two contracts live here:
 *
 * 1. The run contract. POST /api/v1/lapsim/run answers synchronously today: a
 *    completed run returns 200 with the payload, so runLap14 resolves on the
 *    first response. If a future worker answers 202 with a run id, the same
 *    call polls every 2 s. The page code never changes when that day comes.
 *    Synchronous runs are bounded by the platform's per-request time limit
 *    (measured: 300 s, HTTP 504 FUNCTION_INVOCATION_TIMEOUT, 2026-12-02), and
 *    the page says so next to the run button.
 *
 * 2. The thinned channel contract. The 14-DOF state channels arrive at
 *    100 / factor Hz (factor 5, so 20 Hz): kept sample k is record sample
 *    5k of the lap loop's own 100 Hz log. Peak channels (unsprung travel and
 *    hop velocity) carry exact per-bucket _min/_max arrays, so the peak a
 *    marker shows is a true solver extremum even though the line is thinned.
 *    Wheel loads stay at full rate (existing consumers) and add their own
 *    _min/_max buckets. channels_thinning in the payload documents all of it.
 */

export const LAP14_CORNERS = ["fl", "fr", "rl", "rr"] as const;
export type Lap14Corner = (typeof LAP14_CORNERS)[number];
export const CORNER_LABEL: Record<Lap14Corner, "FL" | "FR" | "RL" | "RR"> = {
  fl: "FL",
  fr: "FR",
  rl: "RL",
  rr: "RR",
};

/** Platform cap on one invocation, measured on the earlier deployment (504 after 300.65 s, 2026-12-02). */
export const SYNC_RUN_LIMIT_S = 300;

/**
 * The limit that actually binds today: the studio's own rewrite proxy gives up at
 * `experimental.proxyTimeout`, 30 s by default, and answers 500 "Internal Server
 * Error" (next/dist/server/lib/router-utils/proxy-request.js). Measured 30.0 s on
 * 2026-12-06 through Next 15.5.29, and 30.46 s in production the same day.
 */
export const STUDIO_PROXY_LIMIT_S = 30;

export interface ThinMeta {
  source_hz: number;
  kept_hz: number;
  factor: number;
  alignment: string;
  peaks: string;
}

export interface Lap14Payload {
  status?: string;
  model_version?: string;
  lap_completed?: boolean;
  total_time_s?: number | null;
  sector_times_s?: number[];
  max_speed_kmh?: number;
  min_speed_kmh?: number;
  avg_speed_kmh?: number;
  energy_used_kj?: number;
  avg_power_kw?: number;
  telemetry?: Record<string, unknown>;
  model_assumptions?: Record<string, string>;
}

export function numArray(value: unknown): number[] {
  if (!Array.isArray(value)) return [];
  return value.filter((x): x is number => typeof x === "number" && Number.isFinite(x));
}

export function thinMeta(tel: Record<string, unknown> | undefined): ThinMeta | null {
  const meta = tel?.channels_thinning as Partial<ThinMeta> | undefined;
  if (!meta || typeof meta.factor !== "number") return null;
  return meta as ThinMeta;
}

export interface Channel {
  values: number[];
  /** Exact per-bucket extrema of the full-rate record; null when the channel has none. */
  min: number[] | null;
  max: number[] | null;
}

export function channel(tel: Record<string, unknown> | undefined, name: string): Channel {
  if (!tel) return { values: [], min: null, max: null };
  const values = numArray(tel[name]);
  const min = tel[`${name}_min`] !== undefined ? numArray(tel[`${name}_min`]) : null;
  const max = tel[`${name}_max`] !== undefined ? numArray(tel[`${name}_max`]) : null;
  return { values, min, max };
}

export interface Peak {
  /** The exact extremum, from the per-bucket min/max record. Never a resampled value. */
  value: number;
  /** The bucket it happened in. Kept sample index === bucket index. */
  bucket: number;
  side: "min" | "max";
}

/**
 * The true peak of a channel: the largest entry of the exact bucket extrema.
 * Returns null when the channel carries no extrema, so a caller never mistakes
 * a thinned line sample for the peak.
 */
export function exactPeak(ch: Channel, side: "min" | "max"): Peak | null {
  const extrema = side === "max" ? ch.max : ch.min;
  if (!extrema || extrema.length === 0) return null;
  let bucket = 0;
  for (let i = 1; i < extrema.length; i++) {
    if (side === "max" ? extrema[i] > extrema[bucket] : extrema[i] < extrema[bucket]) bucket = i;
  }
  return { value: extrema[bucket], bucket, side };
}

/** The bucket where |travel| peaks across the four corners, for the 3D view. */
export function peakTravelBucket(tel: Record<string, unknown> | undefined): number | null {
  let best: { mag: number; bucket: number } | null = null;
  for (const c of LAP14_CORNERS) {
    const ch = channel(tel, `unsprung_travel_${c}_mm`);
    for (const side of ["min", "max"] as const) {
      const peak = exactPeak(ch, side);
      if (peak && (best === null || Math.abs(peak.value) > best.mag)) {
        best = { mag: Math.abs(peak.value), bucket: peak.bucket };
      }
    }
  }
  return best?.bucket ?? null;
}

export interface CornerStateAt {
  label: "FL" | "FR" | "RL" | "RR";
  travelMm: number;
  loadN: number;
  wheelSpeedRads: number;
}

/**
 * The corner states the 3D view draws at one kept sample. Travel and wheel
 * speed are thinned (index = bucket); wheel load is full rate, so its record
 * index is bucket * factor. This is the only mapping the 3D component sees:
 * every number on screen is a solver number.
 */
export function cornerStatesAt(
  tel: Record<string, unknown> | undefined,
  bucket: number,
  factor: number,
): CornerStateAt[] {
  return LAP14_CORNERS.map((c) => {
    const travel = channel(tel, `unsprung_travel_${c}_mm`).values;
    const speed = channel(tel, `wheel_speed_${c}_rads`).values;
    const load = channel(tel, `wheel_load_${c}_n`).values;
    return {
      label: CORNER_LABEL[c],
      travelMm: travel[bucket] ?? 0,
      loadN: load[Math.min(bucket * factor, Math.max(load.length - 1, 0))] ?? 0,
      wheelSpeedRads: speed[bucket] ?? 0,
    };
  });
}

/** Body attitude at one kept sample, for the 3D view. Pitch/roll are full rate. */
export function attitudeAt(
  tel: Record<string, unknown> | undefined,
  bucket: number,
  factor: number,
): { pitchDeg: number; rollDeg: number } {
  const pitch = numArray(tel?.pitch_deg);
  const roll = numArray(tel?.roll_deg);
  const i = Math.min(bucket * factor, Math.max(pitch.length - 1, 0));
  return { pitchDeg: pitch[i] ?? 0, rollDeg: roll[i] ?? 0 };
}

export type AuthFetcher = (url: string, options?: RequestInit) => Promise<Response>;

/**
 * How a run failed, from the evidence the page actually received.
 *
 * Three different failures used to be reported as one ("the solver failed"),
 * and they belong to different owners:
 *
 * - transport_cutoff: the studio's own proxy to the API dropped the request.
 *   Next's rewrite proxy gives up at `experimental.proxyTimeout`, 30 s by
 *   default, and answers HTTP 500 with the plain-text body "Internal Server
 *   Error" (next/dist/server/lib/router-utils/proxy-request.js; measured at
 *   30.0 s locally on 2026-12-06 and 30.46 s in production the same day). The
 *   API was still solving and its answer was discarded. The solver did not fail.
 * - backend_waking: Render's own hibernation page answered 503 with
 *   `x-render-routing: hibernate-pending-wake`. A free instance that has been
 *   idle is asleep; it boots in ~13 s and answers ~14 s later, and the request
 *   never reached the solver. Not a gateway failure and not the model's limit.
 * - gateway_cutoff: something in front of the API answered 502, 503 or 504.
 * - api_error / rejected: the API itself answered with a JSON `detail`. That is
 *   the only case where the page may say the run failed, and it quotes the API.
 */
export type LapFailureKind =
  | "transport_cutoff"
  | "backend_waking"
  | "gateway_cutoff"
  | "api_error"
  | "rejected"
  | "quota_exhausted"
  | "concurrent_run"
  | "network_error"
  | "no_run_id"
  | "client_timeout";

export interface LapFailure {
  kind: LapFailureKind;
  status: number;
  message: string;
  /** The API's own words, when the API is what answered. Null when it never answered. */
  apiDetail: string | null;
  elapsedMs: number;
}

export class LapRunError extends Error {
  readonly kind: LapFailureKind;
  readonly status: number;
  readonly apiDetail: string | null;
  readonly elapsedMs: number;

  constructor(failure: LapFailure) {
    super(failure.message);
    this.name = "LapRunError";
    this.kind = failure.kind;
    this.status = failure.status;
    this.apiDetail = failure.apiDetail;
    this.elapsedMs = failure.elapsedMs;
  }
}

/** Seconds, to the precision a stopwatch in a browser can honestly claim. */
export function elapsedSeconds(ms: number): string {
  return (ms / 1000).toFixed(1);
}

/** A diagnostic body, kept short and flattened so it cannot swamp the message. */
function shortBody(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  if (!flat) return "";
  return flat.length > 80 ? `${flat.slice(0, 77)}...` : flat;
}

/**
 * Turn a non-2xx response into the failure it actually is.
 *
 * The discriminator is what the API said, not the status code. FastAPI answers
 * an error of its own with JSON and a `detail` string; the studio's proxy
 * answers a dropped connection with plain text and no `detail`. A 500 on its own
 * proves nothing about the solver, so it is never reported as one.
 */
export async function classifyLapFailure(res: Response, elapsedMs: number): Promise<LapFailure> {
  const raw = await res.text().catch(() => "");
  const contentType = (res.headers.get("content-type") ?? "").toLowerCase();
  let apiDetail: string | null = null;
  if (contentType.includes("json") && raw.trim().length > 0) {
    try {
      const parsed = JSON.parse(raw) as { detail?: unknown; error?: unknown };
      const candidate =
        typeof parsed.detail === "string" ? parsed.detail : typeof parsed.error === "string" ? parsed.error : null;
      if (candidate && candidate.trim().length > 0) apiDetail = candidate.trim();
    } catch {
      apiDetail = null;
    }
  }
  const took = elapsedSeconds(elapsedMs);

  // The two quota refusals are not input errors and must not be reported as one. They also need
  // opposite handling: 402 is terminal until the plan is upgraded or credits are bought, while
  // 429 is the per-account inline concurrency cap - another run of this account's is still in
  // flight - and is transient, so retrying once it finishes is the right move and retrying now
  // is not. The API's own sentence is shown verbatim when it sends one.
  if (res.status === 402) {
    return {
      kind: "quota_exhausted",
      status: 402,
      apiDetail,
      elapsedMs,
      message:
        apiDetail ??
        `This month's simulation allowance is spent, so this run was refused before it started. Nothing was simulated and nothing was kept.`,
    };
  }
  if (res.status === 429) {
    return {
      kind: "concurrent_run",
      status: 429,
      apiDetail,
      elapsedMs,
      message:
        apiDetail ??
        `A run from this account is already in flight, so this one was refused before it started. Nothing was simulated and nothing was kept. Try again once the first one finishes.`,
    };
  }

  if (apiDetail) {
    const apiFailed = res.status >= 500;
    return {
      kind: apiFailed ? "api_error" : "rejected",
      status: res.status,
      apiDetail,
      elapsedMs,
      message: apiFailed
        ? `The API reported an error of its own after ${took} s (HTTP ${res.status}): ${apiDetail}`
        : `The API rejected this run before it started (HTTP ${res.status}): ${apiDetail} Nothing was simulated and nothing was kept.`,
    };
  }

  if (res.status === 504) {
    return {
      kind: "gateway_cutoff",
      status: 504,
      apiDetail: null,
      elapsedMs,
      message: `A gateway in front of the API gave up on this run after ${took} s (HTTP 504). The solver did not report a failure; the connection was closed before it answered, so there is nothing to plot.`,
    };
  }
  if (res.status === 503 && (res.headers.get("x-render-routing") ?? "").trim().toLowerCase() === "hibernate-pending-wake") {
    return {
      kind: "backend_waking",
      status: 503,
      apiDetail: null,
      elapsedMs,
      message: `The API instance was asleep when this run reached it: Render answered HTTP 503 from its hibernation page (x-render-routing: hibernate-pending-wake) after ${took} s. The request never reached the solver, so nothing was simulated and there is nothing to plot. Run it again once the instance has woken.`,
    };
  }
  if (res.status === 502 || res.status === 503) {
    return {
      kind: "gateway_cutoff",
      status: res.status,
      apiDetail: null,
      elapsedMs,
      message: `A gateway in front of the API answered HTTP ${res.status} after ${took} s, so the solver's answer never reached the page. The solver did not report a failure; that is a platform failure, not a limit of the model.`,
    };
  }
  if (res.status >= 500) {
    const body = shortBody(raw);
    return {
      kind: "transport_cutoff",
      status: res.status,
      apiDetail: null,
      elapsedMs,
      message: `The studio's proxy to the API dropped this run after ${took} s (HTTP ${res.status}${body ? `, "${body}"` : ""}). The solver was still working; the request was cut in transport and its result was discarded. The solver did not report a failure.`,
    };
  }
  return {
    kind: "rejected",
    status: res.status,
    apiDetail: null,
    elapsedMs,
    message: `The run was rejected before it started (HTTP ${res.status}). Nothing was simulated and nothing was kept.`,
  };
}

function clientTimeout(startedAt: number): LapRunError {
  const elapsedMs = Date.now() - startedAt;
  return new LapRunError({
    kind: "client_timeout",
    status: 0,
    apiDetail: null,
    elapsedMs,
    message: "The run did not finish within ten minutes. Nothing from it was kept on the page; it may still be running on the API.",
  });
}

/**
 * Run a lap against the async contract. A synchronous backend answers 200 with
 * the finished payload and this resolves at once. A 202 with a run id switches
 * to a 2 s poll until the run is done, failed, or ten minutes have passed.
 *
 * Every failure path reports what was actually observed: a request the transport
 * dropped is never described as a solver failure.
 */
export async function runLap14(
  fetcher: AuthFetcher,
  body: unknown,
  onPhase?: (phase: "running" | "queued" | "polling" | "retrying", note?: string) => void,
): Promise<Lap14Payload> {
  onPhase?.("running");
  const startedAt = Date.now();
  let res: Response;
  try {
    res = await fetcher("/api/v1/lapsim/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (e) {
    const elapsedMs = Date.now() - startedAt;
    const why = e instanceof Error && e.message ? e.message : "no detail";
    throw new LapRunError({
      kind: "network_error",
      status: 0,
      apiDetail: null,
      elapsedMs,
      message: `The request to the API failed ${elapsedSeconds(elapsedMs)} s in, before any answer came back (${why}). Nothing from this run reached the page.`,
    });
  }

  if (res.status === 202) {
    const accepted = (await res.json().catch(() => ({}))) as { run_id?: string; id?: string };
    const runId = accepted.run_id ?? accepted.id;
    if (!runId) {
      throw new LapRunError({
        kind: "no_run_id",
        status: 202,
        apiDetail: null,
        elapsedMs: Date.now() - startedAt,
        message: "The API accepted this run but the response carried no run id, so the page cannot follow it.",
      });
    }
    onPhase?.("queued");
    const deadline = Date.now() + 10 * 60 * 1000;
    for (;;) {
      await new Promise((r) => setTimeout(r, 2000));
      onPhase?.("polling");
      let s: Response;
      try {
        s = await fetcher(`/api/v1/lapsim/runs/${encodeURIComponent(runId)}`);
      } catch {
        // One dropped poll says nothing about the run; the next one will tell.
        if (Date.now() > deadline) throw clientTimeout(startedAt);
        continue;
      }
      if (s.ok) {
        const j = (await s.json().catch(() => ({}))) as {
          status?: string;
          payload?: Lap14Payload;
          error?: string;
          note?: string;
          attempt?: number;
        } & Lap14Payload;
        if (typeof j.note === "string" && j.note) {
          // The API restarted a run the infrastructure killed. That is the
          // customer's business, not ours to keep quiet: say it on the page.
          onPhase?.("retrying", j.note);
        }
        if (j.status === "failed") {
          const why = j.error || "the API did not say why";
          throw new LapRunError({
            kind: "api_error",
            status: 200,
            apiDetail: j.error ?? null,
            elapsedMs: Date.now() - startedAt,
            message: `The API reported that this run failed: ${why}`,
          });
        }
        if (j.status === "done" || j.status === "completed" || j.payload) return j.payload ?? j;
        if (j.total_time_s !== undefined || j.telemetry) return j;
      } else if (s.status === 404) {
        throw new LapRunError({
          kind: "api_error",
          status: 404,
          apiDetail: null,
          elapsedMs: Date.now() - startedAt,
          message: `The API has no record of run ${runId}, so the page cannot follow it. Nothing from this run was kept.`,
        });
      }
      if (Date.now() > deadline) throw clientTimeout(startedAt);
    }
  }

  if (!res.ok) throw new LapRunError(await classifyLapFailure(res, Date.now() - startedAt));

  try {
    return (await res.json()) as Lap14Payload;
  } catch {
    const elapsedMs = Date.now() - startedAt;
    throw new LapRunError({
      kind: "transport_cutoff",
      status: res.status,
      apiDetail: null,
      elapsedMs,
      message: `The API answered HTTP ${res.status} but the body was not readable JSON after ${elapsedSeconds(elapsedMs)} s, so the run's answer was lost in transport.`,
    });
  }
}

/**
 * The exact peak of a full-rate channel, with the time it happened at.
 *
 * The load channels arrive at full rate, so a peak can be placed on the sample
 * it occurred on instead of on the thinned bucket that contains it. Sample k of
 * the full-rate record sits between kept samples floor(k/factor) and the next
 * one, the same mapping the plotted line uses, so marker and line agree.
 */
export function loadPeakAt(
  values: number[],
  factor: number,
  times: number[],
): { value: number; t: number } | null {
  if (!values.length || !times.length) return null;
  let idx = 0;
  for (let k = 1; k < values.length; k++) if (values[k] > values[idx]) idx = k;
  const b = Math.min(Math.floor(idx / factor), times.length - 1);
  const next = times[Math.min(b + 1, times.length - 1)];
  const t = times[b] + ((idx % factor) / factor) * (next - times[b]);
  return { value: values[idx], t };
}

/** What the page offers next to a refusal. Null for failures that offer no action. */
export function refusalAction(kind: LapFailureKind): { label: string; href?: string; dismisses: boolean } | null {
  if (kind === "quota_exhausted") {
    return { label: "Upgrade or buy simulation credits", href: "/pricing", dismisses: false };
  }
  if (kind === "concurrent_run") {
    return { label: "Wait for the running lap, then run again", dismisses: true };
  }
  return null;
}
