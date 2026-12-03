"use client";

import { useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import PlanGate from "../../components/PlanGate";
import PDFExport from "../../components/PDFExport";
import { lap14Report } from "../../lib/report/lap14";
import Plot from "../../components/sim/Plot";
import { useAuth } from "../../contexts/AuthContext";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { LAP14_VEHICLE } from "../../lib/v2/lap14Vehicle";
import { buildTrack } from "../../lib/v2/lap14Track";
import { loadPeakAt } from "../../lib/v2/lap14";
import { INK, LIME, MUTED, FAULT, limeLayout } from "../../lib/chartTheme";
import {
  CORNER_LABEL,
  LAP14_CORNERS,
  LapRunError,
  RUN_CLIENT_TIMEOUT_S,
  SYNC_RUN_LIMIT_S,
  TRACK_LARGEST_MEASURED_M,
  attitudeAt,
  channel,
  cornerStatesAt,
  exactPeak,
  numArray,
  peakTravelBucket,
  runLap14,
  thinMeta,
  type Lap14Payload,
} from "../../lib/v2/lap14";

const VehicleAttitude3D = dynamic(() => import("../../components/v2/instruments/VehicleAttitude3D"), {
  ssr: false,
  loading: () => <div className="h-[320px] rounded-xl border border-white/10" aria-label="Loading 3D view" />,
});

function ChartCard({ title, dataLabel, caption, children }: { title: string; dataLabel: string; caption?: string; sample?: boolean; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-white/10 p-4 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-white font-semibold">{title}</h2>
        <span className="text-xs font-bold uppercase tracking-wider rounded border border-white/20 px-2 py-0.5 text-zinc-300">Test track, {LAP14_VEHICLE.name}, {LAP14_VEHICLE.version}</span>
        <span className="text-xs text-zinc-400">{dataLabel}</span>
      </div>
      {children}
      {caption && <p className="text-xs text-zinc-500">{caption}</p>}
    </div>
  );
}

/** Known limits of the 14-DOF model, from the 2026-12 audit. Shown on every visit, before and after a run. */
const KNOWN_LIMITS: { id: string; text: string }[] = [
  { id: "braking", text: "Braking pitch and the longitudinal load split are not validated against measured data." },
  { id: "bumpstops", text: "Bump stops are missing from the model above 45 m/s, so results above that speed are not trustworthy." },
  { id: "lateral", text: "The lateral result falls 5.3% short in the audit comparison." },
  { id: "cornerexit", text: "The CORNER_EXIT driver collapses at 25 m/s. Check the lap outcome before trusting a corner-exit result." },
];

const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";
const COLORS = [LIME, INK, MUTED, "#57C8DC"];


interface Form {
  length: string;
  radius: string;
  cornerStart: string;
  cornerEnd: string;
}
const DEFAULT_FORM: Form = { length: "300", radius: "80", cornerStart: "100", cornerEnd: "220" };

export default function Lap14Page() {
  const { fetchWithAuth } = useAuth();
  const { setPageVehicle } = useWorkspace();

  // This page solves the solver's built-in default car, not the workspace
  // vehicle, so the header names that car while the page is open.
  useEffect(() => {
    setPageVehicle({ name: LAP14_VEHICLE.name, version: LAP14_VEHICLE.version, note: LAP14_VEHICLE.note });
    return () => setPageVehicle(null);
  }, [setPageVehicle]);
  const [form, setForm] = useState<Form>(DEFAULT_FORM);
  const [result, setResult] = useState<Lap14Payload | null>(null);
  const [trackLen, setTrackLen] = useState(0);
  const [err, setErr] = useState<{ message: string; kind: "timeout" | "failed" } | null>(null);
  const [busy, setBusy] = useState(false);
  const [bucket, setBucket] = useState(0);

  const edit = (k: keyof Form, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const lengthNum = Number(form.length);
  const overCeiling = Number.isFinite(lengthNum) && lengthNum > TRACK_LARGEST_MEASURED_M;

  // Elapsed seconds while a run is in flight, so a long request shows progress
  // instead of a static label.
  const [elapsedS, setElapsedS] = useState(0);
  useEffect(() => {
    if (!busy) {
      setElapsedS(0);
      return;
    }
    const started = Date.now();
    const id = setInterval(() => setElapsedS(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(id);
  }, [busy]);

  async function run() {
    setErr(null);
    const track = buildTrack(form);
    if ("error" in track) {
      setErr({ message: (track as { error: string }).error, kind: "failed" });
      return;
    }
    setBusy(true);
    try {
      const res = await runLap14(fetchWithAuth as never, {
        ...track,
        solver_mode: "DYNAMIC_TRANSIENT_14DOF",
        tire_model: "DYNAMIC",
      });
      const tel = res.telemetry;
      if (!tel || channel(tel, "unsprung_travel_fl_mm").values.length === 0) {
        setResult(null);
        setErr({ message: "The run finished but returned no 14-DOF channels, so there is nothing to plot.", kind: "failed" });
      } else {
        setResult(res);
        setTrackLen(track.distances[track.distances.length - 1]);
        const pb = peakTravelBucket(tel);
        setBucket(pb ?? 0);
      }
    } catch (e) {
      setResult(null);
      const message = e instanceof LapRunError || e instanceof Error ? e.message : "The run failed.";
      // status 0 is this page's own state: no HTTP answer (client timeout or a dropped connection).
      const kind = e instanceof LapRunError && e.status === 0 ? "timeout" : "failed";
      setErr({ message, kind });
    } finally {
      setBusy(false);
    }
  }

  const tel = result?.telemetry;
  const meta = thinMeta(tel);
  const factor = meta?.factor ?? 5;
  const times = useMemo(() => numArray(tel?.channel_times_s), [tel]);
  const nBuckets = times.length;

  const travelPlot = useMemo(() => {
    if (!tel || nBuckets === 0) return null;
    const data: Record<string, unknown>[] = [];
    const annotations: Record<string, unknown>[] = [];
    LAP14_CORNERS.forEach((c, i) => {
      const ch = channel(tel, `unsprung_travel_${c}_mm`);
      data.push({ x: times, y: ch.values, name: CORNER_LABEL[c], type: "scatter", mode: "lines", line: { color: COLORS[i], width: 2 }, hovertemplate: `${CORNER_LABEL[c]} %{y:.2f} mm at %{x:.2f} s<extra></extra>` });
      for (const side of ["min", "max"] as const) {
        const p = exactPeak(ch, side);
        if (p && p.bucket < times.length) {
          data.push({ x: [times[p.bucket]], y: [p.value], name: `${CORNER_LABEL[c]} ${side}`, showlegend: false, type: "scatter", mode: "markers", marker: { color: FAULT, size: 8, symbol: "diamond" }, hovertemplate: `${CORNER_LABEL[c]} ${side} ${p.value.toFixed(3)} mm (exact)<extra></extra>` });
        }
      }
    });
    const shapes = [{ type: "line", x0: times[bucket], x1: times[bucket], yref: "paper", y0: 0, y1: 1, line: { color: "#FFFFFF", width: 1 } }];
    return { data, layout: limeLayout("Unsprung travel", "Time (s)", "Travel (mm)", { shapes, annotations }) };
  }, [tel, times, nBuckets, bucket]);

  const loadPlot = useMemo(() => {
    if (!tel || nBuckets === 0) return null;
    const data: Record<string, unknown>[] = [];
    LAP14_CORNERS.forEach((c, i) => {
      const ch = channel(tel, `wheel_load_${c}_n`);
      const x = ch.values.map((_, k) => {
        const b = Math.min(Math.floor(k / factor), times.length - 1);
        const next = times[Math.min(b + 1, times.length - 1)];
        return times[b] + ((k % factor) / factor) * (next - times[b]);
      });
      data.push({ x, y: ch.values, name: CORNER_LABEL[c], type: "scatter", mode: "lines", line: { color: COLORS[i], width: 2 }, hovertemplate: `${CORNER_LABEL[c]} %{y:.0f} N<extra></extra>` });
      // The load channel is full rate, so the peak can be placed at the exact
      // sample it happened on rather than at the bucket that contains it.
      const peak = loadPeakAt(ch.values, factor, times);
      if (peak) {
        data.push({ x: [peak.t], y: [peak.value], showlegend: false, type: "scatter", mode: "markers", marker: { color: FAULT, size: 8, symbol: "diamond" }, hovertemplate: `${CORNER_LABEL[c]} peak ${peak.value.toFixed(0)} N at ${peak.t.toFixed(2)} s (exact)<extra></extra>` });
      }
    });
    return { data, layout: limeLayout("Wheel load", "Time (s)", "Load (N)") };
  }, [tel, times, nBuckets, factor]);

  const att = tel ? attitudeAt(tel, bucket, factor) : null;
  const corners = tel ? cornerStatesAt(tel, bucket, factor) : [];

  return (
    <PlanGate required="PRO" feature="14-DOF lap simulation">
      <main id="main-content" className="p-4 md:p-8 overflow-y-auto h-full space-y-6">
        <header className="space-y-1">
          <h1 className="text-2xl font-bold text-white">14-DOF lap</h1>
          <p className="text-sm text-zinc-400 max-w-3xl">
            A short lap on the 14-DOF transient model. The page shows what the solver produced: unsprung travel, wheel load and body attitude per corner. Nothing is filled in when a channel is missing.
          </p>
        </header>

        <div role="note" data-testid="sim-only-banner" className="rounded-xl border border-sky-400/30 bg-sky-400/5 p-3 text-sm text-sky-100 max-w-3xl">
          Simulation only. No measured vehicle, tyre or rig data backs these numbers, and the model is not correlated to a real car.
        </div>
        <section data-testid="known-limits" aria-label="Known limits of this model" className="rounded-xl border border-white/10 p-4 max-w-3xl space-y-2">
          <h2 className="text-white font-semibold text-sm">Known limits of the 14-DOF model</h2>
          <ul className="list-disc pl-5 space-y-1 text-sm text-zinc-300">
            {KNOWN_LIMITS.map((l) => (
              <li key={l.id} data-testid={`limit-${l.id}`}>{l.text}</li>
            ))}
          </ul>
        </section>

        <div role="note" className="rounded-xl border border-amber-400/30 bg-amber-400/5 p-3 text-sm text-amber-100 max-w-3xl">
          Bounded runs only, and the limits are measured rather than assumed. A run is one request, and the platform stops a request at {SYNC_RUN_LIMIT_S} s. On production on 2026-12-03 a 1210 m lap finished in 96 s of wall time, and a {TRACK_LARGEST_MEASURED_M} m lap finished too: 77.06 s lap time at 199.3 km/h, about four minutes of wall time. Nothing in the solver or the request schema caps track length, and the length at which a lap would outrun the {SYNC_RUN_LIMIT_S} s request cap has not been measured. This page warns above the longest track measured and never shows part of a lap as if it were the lap.
        </div>

        <section className="grid md:grid-cols-4 gap-3">
          {([["Track length (m)", "length"], ["Corner radius (m)", "radius"], ["Corner starts at (m)", "cornerStart"], ["Corner ends at (m)", "cornerEnd"]] as [string, keyof Form][]).map(([t, k]) => (
            <label key={k} className="space-y-1 block">
              <span className={lbl}>{t}</span>
              <input aria-label={t} inputMode="decimal" className={box} value={form[k]} onChange={(e) => edit(k, e.target.value)} />
            </label>
          ))}
        </section>
        <p className="text-xs text-zinc-500 max-w-3xl">
          The track is a straight with one constant-radius corner on flat ground, built from the four numbers above. Give the corner the same start and end and the whole track is straight: the solver is asked for zero curvature everywhere, and roll and load split come back zero. It is a test track you define, not a surveyed circuit. Vehicle parameters come from the 14-DOF solver default car (800 kg), not the workspace vehicle. The run starts from rest at the start line and accelerates down the first straight, so a lap time here is a standing-start lap and is not comparable with a flying-start quasi-steady lap from the ApexSim page.
        </p>
        {overCeiling && (
          <div role="alert" className="text-sm text-amber-300">
            {lengthNum} m is past the longest track measured to finish in one request ({TRACK_LARGEST_MEASURED_M} m). It may finish, and it may be cut off; the length at which a lap outruns the {SYNC_RUN_LIMIT_S} s request cap has not been measured. Either way nothing partial is kept.
          </div>
        )}

        <div className="flex flex-wrap gap-2 items-center">
          <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">
            {busy ? `Running, ${elapsedS} s of up to ${RUN_CLIENT_TIMEOUT_S} s` : (result || err ? "Run 14-DOF lap again" : "Run 14-DOF lap")}
          </button>
          <PDFExport
            fileName={`Lap14_${form.length}m_${form.radius}m`}
            buildReport={() =>
              lap14Report({
                result,
                track: {
                  length: Number(form.length),
                  radius: Number(form.radius),
                  cornerStart: Number(form.cornerStart),
                  cornerEnd: Number(form.cornerEnd),
                },
                knownLimits: KNOWN_LIMITS.map((l) => l.text),
              })
            }
          />
        </div>
        {err && (
          <div role="alert" data-testid={`run-${err.kind}`} className="rounded-xl border border-rose-400/30 bg-rose-400/5 p-3 max-w-3xl space-y-2">
            <p className="text-sm font-semibold text-rose-200">
              {err.kind === "timeout" ? "No result: the request ended without an answer" : "Run failed"}
            </p>
            <p className="text-sm text-rose-100/90">{err.message}</p>
            <button onClick={run} disabled={busy} className="px-3 py-1.5 rounded-lg border border-rose-300/40 bg-rose-400/10 text-rose-100 font-semibold text-xs disabled:opacity-50">
              Retry
            </button>
          </div>
        )}

        {!result && !err && !busy && (
          <div className="rounded-xl border border-white/10 p-6 text-sm text-zinc-400 max-w-3xl">No run yet. Set a short track and run it to see unsprung travel, wheel load and the vehicle view.</div>
        )}

        {result && tel && travelPlot && loadPlot && (
          <section className="space-y-5" aria-live="polite">
            <div className="grid md:grid-cols-4 gap-3">
              {([
                ["Lap time", result.total_time_s != null ? `${result.total_time_s.toFixed(2)} s` : "not returned"],
                ["Top speed", result.max_speed_kmh != null ? `${result.max_speed_kmh.toFixed(1)} km/h` : "not returned"],
                ["Track", `${trackLen} m`],
                ["Outcome", result.lap_completed === false ? "lap not completed" : result.lap_completed ? "lap completed" : "not returned"],
              ] as [string, string][]).map(([t, v]) => (
                <div key={t} className="p-4 rounded-xl border border-white/10">
                  <div className={lbl}>{t}</div>
                  <div className="text-white text-lg font-semibold font-mono">{v}</div>
                </div>
              ))}
            </div>

            <ChartCard
              title="Unsprung travel"
              dataLabel={`14-DOF solver, ${meta ? `${meta.kept_hz} Hz line` : "thinned line"}`}
              caption="Red diamonds are the exact solver extremes, taken from the full-rate record, not from the thinned line; the value is exact and the marker sits at its bucket, which is the closest the thinned line can place it. This is the hub height above its static position: negative is the hub below static, so the corner is loaded and the tyre squashed; positive is the hub above it, so the corner is unloaded."
            >
              <Plot data={travelPlot.data as never} layout={travelPlot.layout} style={{ width: "100%", height: 320 }} useResizeHandler />
            </ChartCard>

            <ChartCard
              title="Wheel load"
              dataLabel="14-DOF solver, full-rate record"
              caption="Red diamonds mark each corner's exact peak load, placed at the full-rate sample where it happened, not at the nearest plotted point."
            >
              <Plot data={loadPlot.data as never} layout={loadPlot.layout} style={{ width: "100%", height: 300 }} useResizeHandler />
            </ChartCard>

            {att && nBuckets > 0 && (
              <ChartCard
                title="Vehicle view"
                dataLabel="pitch, roll, travel, wheel load and wheel speed from the solver"
                  caption="Starts at the sample with the largest wheel travel. Travel is drawn x8 so it is visible; the true values are in the readout. The wheels are drawn against the arch: a loaded corner, which the solver reports as negative travel, tucks its wheel up, and an unloaded corner hangs it down. The body pitches and rolls over them. The car shape is schematic."
              >
                <VehicleAttitude3D className="h-[380px] w-full rounded-xl overflow-hidden md:h-[440px]" pitchDeg={att.pitchDeg} rollDeg={att.rollDeg} corners={corners} />
                <div className="flex items-center gap-3 text-xs text-zinc-300">
                  <label htmlFor="scrub14" className={lbl}>Time</label>
                  <input id="scrub14" type="range" min={0} max={nBuckets - 1} value={bucket} onChange={(e) => setBucket(Number(e.target.value))} className="flex-1 accent-[#C8F04B]" />
                  <span className="font-mono">{times[bucket]?.toFixed(2)} s</span>
                </div>
                <div className="text-xs font-mono text-zinc-300 flex flex-wrap gap-x-5">
                  <span>pitch {att.pitchDeg.toFixed(3)} deg</span>
                  <span>roll {att.rollDeg.toFixed(3)} deg</span>
                  {corners.map((c) => (
                    <span key={c.label}>{c.label} {c.travelMm.toFixed(2)} mm, {c.loadN.toFixed(0)} N</span>
                  ))}
                </div>
              </ChartCard>
            )}
            {meta && <p className="text-xs text-zinc-500 max-w-3xl">Travel lines show every {meta.factor}th sample of the {meta.source_hz} Hz record. The red peak markers come from the full-rate record, so a thinned line never hides a peak.</p>}
          </section>
        )}
      </main>
    </PlanGate>
  );
}
