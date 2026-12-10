/**
 * lib/report/lap14.ts
 *
 * The export document for /14dof. It turns one finished lap payload and the
 * model's known limits into a report. The track in the document is read from
 * the payload's own distance and curvature channels, never from the page's
 * form, so a document can never describe a track the run did not drive.
 *
 * The lap payload is thinned (every `factor`-th sample is kept) but carries
 * exact per-bucket extrema, so the corner table prints true solver peaks while
 * the charts print the kept line.
 */

import {
  ReportChart,
  ReportDocument,
  ReportField,
  ReportSection,
  absent,
  chart,
  charts,
  field,
  fmt,
  num,
  numField,
  str,
  uniqueLines,
} from "./model";
import { generatedDocId } from "../reportHonesty";
import { CORNER_LABEL, LAP14_CORNERS, channel, exactPeak, numArray, thinMeta, type Lap14Payload } from "../v2/lap14";
import { LAP14_VEHICLE } from "../v2/lap14Vehicle";

export interface Lap14Track {
  /** Distance the run covered, from the payload's own distance channel. */
  length: number;
  /** The corner the curvature channel shows, when it shows one. */
  corner: { radius: number; start: number; end: number } | null;
}

export interface Lap14ReportInput {
  result: Lap14Payload | null;
  knownLimits: string[];
  /**
   * True while a lap is in flight. The export then carries no run at all: the
   * previous lap must never be printed under the track now in the form.
   */
  running?: boolean;
  now?: Date;
}

/** The solver's own threshold for corner mode, used here to find the corner in the record. */
const CORNER_CURVATURE = 0.002;

const NO_TRACK = "The lap payload carries no distance channel, so the track it simulated is not printed.";

/** A payload channel, whether it arrives as a bare array or as {values: []}. */
function seriesOf(value: unknown): number[] {
  if (Array.isArray(value)) return numArray(value);
  if (value && typeof value === "object" && "values" in (value as Record<string, unknown>)) {
    return numArray((value as Record<string, unknown>).values);
  }
  return [];
}

/**
 * The track the run actually drove, read from the run's own channels.
 *
 * This is the fix for a document that described a 1210 m track while printing
 * a 300 m run: the track now comes from the payload, so the two cannot part.
 */
export function trackFromPayload(result: Lap14Payload | null): Lap14Track | null {
  const tel = result?.telemetry as Record<string, unknown> | undefined;
  const distances = seriesOf(tel?.distances);
  if (distances.length < 2) return null;
  const length = distances[distances.length - 1];

  const curvatures = seriesOf(tel?.curvatures);
  const n = Math.min(curvatures.length, distances.length);
  let first = -1;
  let last = -1;
  const magnitudes: number[] = [];
  for (let i = 0; i < n; i++) {
    const k = Math.abs(curvatures[i]);
    if (k > CORNER_CURVATURE) {
      if (first < 0) first = i;
      last = i;
      magnitudes.push(k);
    }
  }
  if (first < 0) return { length, corner: null };
  magnitudes.sort((a, b) => a - b);
  const median = magnitudes[Math.floor(magnitudes.length / 2)];
  if (!(median > 0)) return { length, corner: null };

  // The track builder ramps curvature in and out over a few metres, so the
  // non-zero span is wider than the corner itself. The corner is the section at
  // full radius: the first and last sample within 10% of the median curvature.
  const full = median * 0.9;
  let cornerStart = distances[first];
  let cornerEnd = distances[last];
  for (let i = first; i <= last; i++) {
    if (Math.abs(curvatures[i]) >= full) {
      cornerStart = distances[i];
      break;
    }
  }
  for (let i = last; i >= first; i--) {
    if (Math.abs(curvatures[i]) >= full) {
      cornerEnd = distances[i];
      break;
    }
  }
  return {
    length,
    corner: { radius: 1 / median, start: cornerStart, end: cornerEnd },
  };
}

function trackLine(track: Lap14Track): string {
  const base = `${track.length.toFixed(0)} m test track`;
  if (!track.corner) return `${base} · no corner in the curvature channel`;
  return `${base} · one ${track.corner.radius.toFixed(0)} m corner from ${track.corner.start.toFixed(0)} to ${track.corner.end.toFixed(0)} m`;
}

/** Every nth sample, so a long lap record still fits a readable page. */
const MAX_POINTS = 400;

function decimate(x: number[], y: number[], max = MAX_POINTS): { x: number[]; y: number[] } {
  if (x.length <= max) return { x, y };
  const stride = Math.ceil(x.length / max);
  const ox: number[] = [];
  const oy: number[] = [];
  for (let i = 0; i < x.length; i += stride) {
    ox.push(x[i]);
    oy.push(y[i]);
  }
  return { x: ox, y: oy };
}

function provenance(input: Lap14ReportInput): ReportField[] {
  const { result } = input;
  const model = str(result?.model_version);
  const meta = thinMeta(result?.telemetry);
  const track = trackFromPayload(result);

  return [
    field(
      "Vehicle",
      `${LAP14_VEHICLE.name} · ${LAP14_VEHICLE.version} · ${LAP14_VEHICLE.note} (not echoed by the lap response).`
    ),
    track
      ? field("Track", `${trackLine(track)} (read from the run's distance and curvature channels)`)
      : absent("Track", NO_TRACK),
    field("Tire model", "DYNAMIC, as requested for this run"),
    model
      ? field("Solver", `DYNAMIC_TRANSIENT_14DOF · model ${model}`)
      : field("Solver", "DYNAMIC_TRANSIENT_14DOF"),
    absent("Run id", "The lap response carries no run id, so none is printed."),
    meta
      ? field("Channel rate", `${meta.kept_hz} Hz kept from a ${meta.source_hz} Hz record`)
      : absent("Channel rate", "The payload carried no thinning metadata."),
    absent(
      "Telemetry reference",
      "The run produces its own channels; no measured telemetry is attached, so no correlation is computed."
    ),
    absent(
      "Validation status",
      "No measured vehicle, tyre or rig data backs the model; it is not correlated to a real car."
    ),
  ];
}

function runSection(input: Lap14ReportInput): ReportSection {
  const { result } = input;
  const why = "The lap payload did not return this field.";
  const track = trackFromPayload(result);
  const noCorner = "The curvature channel shows no corner on this run.";
  const trackFields: ReportField[] = track
    ? [
        field("Track length", track.length.toFixed(0), "m"),
        track.corner
          ? field("Corner radius", track.corner.radius.toFixed(0), "m")
          : absent("Corner radius", noCorner),
        track.corner
          ? field("Corner entry", track.corner.start.toFixed(0), "m")
          : absent("Corner entry", noCorner),
        track.corner
          ? field("Corner exit", track.corner.end.toFixed(0), "m")
          : absent("Corner exit", noCorner),
      ]
    : [
        absent("Track length", NO_TRACK),
        absent("Corner radius", NO_TRACK),
        absent("Corner entry", NO_TRACK),
        absent("Corner exit", NO_TRACK),
      ];
  return {
    title: "Run definition",
    intro:
      "One lap on the 14-DOF transient model. The track below is read from the run's own distance and curvature channels, not from the page's form.",
    fields: [
      ...trackFields,
      numField("Lap time", result?.total_time_s, "s", 2, why),
      numField("Top speed", result?.max_speed_kmh, "km/h", 1, why),
      numField("Minimum speed", result?.min_speed_kmh, "km/h", 1, why),
      numField("Average speed", result?.avg_speed_kmh, "km/h", 1, why),
      numField("Energy used", result?.energy_used_kj, "kJ", 1, why),
      numField("Average power", result?.avg_power_kw, "kW", 1, why),
      lapOutcome(result, why),
      // No sector-times row on purpose. The frozen solver does not measure
      // sectors: dynamic_lap_sim.py sets sec_times = [total_time / n_sec] * n_sec,
      // so the payload's sector_times_s is the lap time divided into equal parts
      // and echoed back. Printing that beside a lap time would read as measured
      // splits. Silence is the honest option here.
    ],
  };
}

/** Per-corner extremes, taken from the exact bucket extrema, never the thinned line. */
function cornerTable(result: Lap14Payload | null): ReportSection | null {
  const tel = result?.telemetry;
  if (!tel) return null;
  const rows: string[][] = [];
  for (const c of LAP14_CORNERS) {
    const travel = channel(tel, `unsprung_travel_${c}_mm`);
    const load = channel(tel, `wheel_load_${c}_n`);
    const tMin = exactPeak(travel, "min");
    const tMax = exactPeak(travel, "max");
    const lMax = exactPeak(load, "max");
    if (!tMin && !tMax && !lMax) continue;
    rows.push([
      CORNER_LABEL[c],
      tMin ? tMin.value.toFixed(2) : "—",
      tMax ? tMax.value.toFixed(2) : "—",
      lMax ? lMax.value.toFixed(0) : "—",
    ]);
  }
  if (rows.length === 0) return null;
  return {
    title: "Corner extremes",
    intro: "Exact extrema of the full-rate record, per corner. Negative travel is bump.",
    table: {
      columns: ["Corner", "Travel min (mm)", "Travel max (mm)", "Peak load (N)"],
      rows,
    },
  };
}

function chartsSection(result: Lap14Payload | null): ReportSection | null {
  const tel = result?.telemetry;
  const times = numArray(tel?.channel_times_s);
  if (!tel || times.length < 2) return null;

  const factor = thinMeta(tel)?.factor ?? 1;
  const travel: ReportChart[] = [];
  const loads: ReportChart[] = [];

  const travelSeries = LAP14_CORNERS.map((c) => {
    const ch = channel(tel, `unsprung_travel_${c}_mm`);
    const d = decimate(times, ch.values);
    return { name: CORNER_LABEL[c], x: d.x, y: d.y };
  });

  const loadSeries = LAP14_CORNERS.map((c) => {
    const ch = channel(tel, `wheel_load_${c}_n`);
    const x = ch.values.map((_, k) => {
      const b = Math.min(Math.floor(k / factor), times.length - 1);
      const next = times[Math.min(b + 1, times.length - 1)];
      return times[b] + ((k % factor) / factor) * (next - times[b]);
    });
    const d = decimate(x, ch.values);
    return { name: CORNER_LABEL[c], x: d.x, y: d.y };
  });

  const t = chart({
    title: "Unsprung travel",
    xLabel: "Time (s)",
    yLabel: "Travel (mm)",
    series: travelSeries,
    note: "Kept line, decimated for the page. The corner table carries the exact extremes.",
  });
  const l = chart({
    title: "Wheel load",
    xLabel: "Time (s)",
    yLabel: "Load (N)",
    series: loadSeries,
    note: "Kept line, decimated for the page. Peak loads are in the corner table.",
  });
  travel.push(...charts(t));
  loads.push(...charts(l));
  if (travel.length + loads.length === 0) return null;
  return { title: "Channels the run produced", charts: [...travel, ...loads] };
}

/** What the run did: completed, or stopped at the distance the payload reports. */
function lapOutcome(result: Lap14Payload | null, why: string): ReportField {
  if (typeof result?.lap_completed !== "boolean") return absent("Lap outcome", why);
  if (result.lap_completed) return field("Lap outcome", "completed");
  const stopped = num((result as Record<string, unknown>)?.termination_distance_m);
  const reason = str((result as Record<string, unknown>)?.termination_reason);
  const parts = ["not completed"];
  if (stopped != null) parts.push(`stopped at ${stopped.toFixed(0)} m`);
  if (reason) parts.push(reason);
  return field("Lap outcome", parts.join(" · "));
}

export function lap14Report(input: Lap14ReportInput): ReportDocument {
  const now = input.now ?? new Date();
  const running = Boolean(input.running);
  // While a lap is in flight the payload is the previous run. Nothing here may
  // read it: the document refuses instead of describing a run that is not the
  // one the page is now set up for.
  const effective: Lap14ReportInput = { ...input, result: running ? null : input.result };
  const hasRun = Boolean(effective.result?.telemetry);
  const track = hasRun ? trackFromPayload(effective.result) : null;
  const sections: ReportSection[] = [];

  if (hasRun) {
    sections.push(runSection(effective));
    const corners = cornerTable(effective.result);
    if (corners) sections.push(corners);
    const chans = chartsSection(effective.result);
    if (chans) sections.push(chans);
  }

  const subject = running
    ? "14-DOF lap · a lap is in flight"
    : hasRun
      ? `14-DOF lap · ${track ? trackLine(track) : "track not in the payload"}`
      : "14-DOF lap · no run in this export";

  return {
    title: "14-DOF lap report",
    subject,
    docId: generatedDocId(now),
    generatedAt: now.toISOString(),
    hasRun,
    emptyReason: hasRun
      ? undefined
      : running
        ? "A lap is running, so there is no finished run to export. This document only ever carries a completed lap, never the previous one under the track now in the form. Export again when the lap finishes."
        : "This page has not run a lap yet, so there is no run data to report. Run the lap, then export again.",
    provenance: provenance(effective),
    sections,
    caveats: uniqueLines([
      "Simulation only: no measured vehicle, tyre or rig data backs these numbers, and the model is not correlated to a real car.",
      "Vehicle parameters: this page sends no vehicle with the request, so the backend builds its lap-sim default car (800 kg; springs, anti-roll bars, aero, gearing and tyres are set by the backend), not the workspace vehicle. Calling the solver directly with its own DynamicVehicleParams defaults is a different parameter set and returns a different lap time and top speed on the same track, so only this page's run is reproduced here.",
      ...input.knownLimits,
      ...(Array.isArray(input.result?.solver_warnings) ? input.result!.solver_warnings! : []),
    ]),
    badge: "SIMULATION PROVENANCE (UNVALIDATED)",
  };
}
