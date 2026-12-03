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

/** Platform cap measured in production on 2026-12-02: 504 after 300.65 s. */
export const SYNC_RUN_LIMIT_S = 300;

/**
 * How long the page waits on its own request before it stops waiting and says so.
 * The platform cap is 300 s; this leaves room for the platform's own 504 to
 * arrive first, so a hung request ends in a timeout state instead of hanging.
 */
export const RUN_CLIENT_TIMEOUT_S = SYNC_RUN_LIMIT_S + 30;

/**
 * Longest track measured to complete in one request on production, 2026-12-03:
 * a 4000 m lap finished with a 77.06 s lap time at 199.3 km/h after roughly four
 * minutes of wall time, and a 1210 m lap took 96 s. Nothing in the solver or the
 * request schema caps track length, and the length at which a lap would outrun
 * the 300 s request cap has not been measured, so this number is what is known
 * to work rather than a limit the solver applies.
 *
 * An earlier version of this copy claimed a 4000 m lap was cut off at about
 * 103 s with a gateway error. That is contradicted by the completion above and
 * has been removed.
 */
export const TRACK_LARGEST_MEASURED_M = 4000;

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

export class LapRunError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "LapRunError";
  }
}

/**
 * Run a lap against the async contract. A synchronous backend answers 200 with
 * the finished payload and this resolves at once. A 202 with a run id switches
 * to a 2 s poll until the run is done, failed, or ten minutes have passed.
 */
export async function runLap14(
  fetcher: AuthFetcher,
  body: unknown,
  onPhase?: (phase: "running" | "queued" | "polling") => void,
  options?: { clientTimeoutS?: number },
): Promise<Lap14Payload> {
  onPhase?.("running");
  const startedAt = Date.now();
  const elapsedS = () => Math.round((Date.now() - startedAt) / 1000);
  const clientTimeoutS = options?.clientTimeoutS ?? RUN_CLIENT_TIMEOUT_S;
  const controller = typeof AbortController === "undefined" ? null : new AbortController();
  const abortTimer = controller ? setTimeout(() => controller.abort(), clientTimeoutS * 1000) : null;

  let res: Response;
  try {
    res = await fetcher("/api/v1/lapsim/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller?.signal,
    });
  } catch (e) {
    if (controller?.signal.aborted) {
      throw new LapRunError(
        0,
        `No response after ${elapsedS()} s, so the page stopped waiting at its ${clientTimeoutS} s client limit. The solver may still be running server-side. Retry, or shorten the track.`,
      );
    }
    throw new LapRunError(
      0,
      `The request ended after ${elapsedS()} s without an HTTP status (${describeNetworkError(e)}). No result was received, so the page cannot tell whether the run was accepted. Retry.`,
    );
  } finally {
    if (abortTimer) clearTimeout(abortTimer);
  }

  if (res.status === 202) {
    const accepted = (await res.json().catch(() => ({}))) as { run_id?: string; id?: string };
    const runId = accepted.run_id ?? accepted.id;
    if (!runId) throw new LapRunError(202, "Run accepted but the response carried no run id.");
    onPhase?.("queued");
    const deadline = Date.now() + 10 * 60 * 1000;
    let missedStatusChecks = 0;
    for (;;) {
      if (Date.now() > deadline) {
        throw new LapRunError(
          0,
          `The run did not finish within ten minutes (run ${runId} was still going at ${elapsedS()} s).`,
        );
      }
      await new Promise((r) => setTimeout(r, 2000));
      onPhase?.("polling");
      let s: Response;
      try {
        s = await fetcher(`/api/v1/lapsim/runs/${encodeURIComponent(runId)}`);
      } catch (e) {
        missedStatusChecks += 1;
        if (missedStatusChecks >= 3) {
          throw new LapRunError(
            0,
            `Lost contact with run ${runId} at ${elapsedS()} s: ${missedStatusChecks} status checks in a row got no HTTP response (${describeNetworkError(e)}). The run may still finish server-side; retry to start a new one.`,
          );
        }
        continue;
      }
      missedStatusChecks = 0;
      if (s.ok) {
        const j = (await s.json()) as { status?: string; payload?: Lap14Payload; error?: string } & Lap14Payload;
        if (j.status === "failed") throw new LapRunError(200, j.error || "The run failed.");
        if (j.status === "done" || j.payload) return j.payload ?? j;
        if (j.total_time_s !== undefined || j.telemetry) return j;
      }
    }
  }

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    const detail = text.length > 0 && text.length < 400 ? `: ${text}` : "";
    if (res.status === 502 || res.status === 503 || res.status === 504) {
      const platform =
        res.status === 504
          ? `The platform stopped this run at the ${SYNC_RUN_LIMIT_S} s request limit; the lap needs more integration time than one request allows today.`
          : `The platform returned HTTP ${res.status} with no solver result: the request was dropped before the solver answered. That is the platform, not a solver verdict on the car.`;
      throw new LapRunError(
        res.status,
        `${platform} The longest track measured to complete in one request is ${TRACK_LARGEST_MEASURED_M} m (about four minutes of wall time). Shorten the track and retry.`,
      );
    }
    if (res.status >= 500) {
      throw new LapRunError(
        res.status,
        "The solver failed before it returned a result, so there is nothing to plot. Nothing from this run was kept.",
      );
    }
    throw new LapRunError(
      res.status,
      `The run was rejected before it started${detail}. Nothing was simulated and nothing was kept.`,
    );
  }
  return (await res.json()) as Lap14Payload;
}

/** A thrown fetch has no status; name what the browser said instead of showing it raw. */
function describeNetworkError(e: unknown): string {
  const raw = e instanceof Error ? e.message : String(e);
  if (/failed to fetch|networkerror|load failed/i.test(raw)) {
    return "the connection to the server dropped before it answered";
  }
  return raw;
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
