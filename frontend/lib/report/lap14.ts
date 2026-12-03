/**
 * lib/report/lap14.ts
 *
 * The export document for /14dof. The page holds one lap payload, the track it
 * built and the model's known limits; this turns exactly those into a report.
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
  length: number;
  radius: number;
  cornerStart: number;
  cornerEnd: number;
}

export interface Lap14ReportInput {
  result: Lap14Payload | null;
  track: Lap14Track;
  knownLimits: string[];
  now?: Date;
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
  const { result, track } = input;
  const model = str(result?.model_version);
  const meta = thinMeta(result?.telemetry);

  return [
    field(
      "Vehicle",
      `${LAP14_VEHICLE.name} · ${LAP14_VEHICLE.version} · ${LAP14_VEHICLE.note} (not echoed by the lap response).`
    ),
    field(
      "Track",
      `${track.length} m test track · one ${track.radius} m corner from ${track.cornerStart} to ${track.cornerEnd} m`
    ),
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
  const { result, track } = input;
  const why = "The lap payload did not return this field.";
  return {
    title: "Run definition",
    intro: "One lap on the 14-DOF transient model over the test track defined below.",
    fields: [
      field("Track length", track.length.toFixed(0), "m"),
      field("Corner radius", track.radius.toFixed(0), "m"),
      field("Corner entry", track.cornerStart.toFixed(0), "m"),
      field("Corner exit", track.cornerEnd.toFixed(0), "m"),
      numField("Lap time", result?.total_time_s, "s", 2, why),
      numField("Top speed", result?.max_speed_kmh, "km/h", 1, why),
      numField("Minimum speed", result?.min_speed_kmh, "km/h", 1, why),
      numField("Average speed", result?.avg_speed_kmh, "km/h", 1, why),
      numField("Energy used", result?.energy_used_kj, "kJ", 1, why),
      numField("Average power", result?.avg_power_kw, "kW", 1, why),
      typeof result?.lap_completed === "boolean"
        ? field("Lap outcome", result.lap_completed ? "completed" : "not completed")
        : absent("Lap outcome", why),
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

export function lap14Report(input: Lap14ReportInput): ReportDocument {
  const now = input.now ?? new Date();
  const hasRun = Boolean(input.result?.telemetry);
  const sections: ReportSection[] = [];

  if (hasRun) {
    sections.push(runSection(input));
    const corners = cornerTable(input.result);
    if (corners) sections.push(corners);
    const chans = chartsSection(input.result);
    if (chans) sections.push(chans);
  }

  const subject = hasRun
    ? `14-DOF lap · ${input.track.length} m test track · ${input.track.radius} m corner`
    : "14-DOF lap · no run in this export";

  return {
    title: "14-DOF lap report",
    subject,
    docId: generatedDocId(now),
    generatedAt: now.toISOString(),
    hasRun,
    emptyReason: hasRun
      ? undefined
      : "This page has not run a lap yet, so there is no run data to report. Run the lap, then export again.",
    provenance: provenance(input),
    sections,
    caveats: uniqueLines([
      "Simulation only: no measured vehicle, tyre or rig data backs these numbers, and the model is not correlated to a real car.",
      "Vehicle parameters: this page sends no vehicle with the request, so the run is the 14-DOF solver's built-in default car, not the workspace vehicle. Calling the solver directly with its own DynamicVehicleParams defaults is a different parameter set and returns a different lap time and top speed on the same track, so only this page's run is reproduced here.",
      ...input.knownLimits,
    ]),
    badge: "SIMULATION PROVENANCE (UNVALIDATED)",
  };
}
