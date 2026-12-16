"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import PlanGate from "../../components/PlanGate";
import PDFExport from "../../components/PDFExport";
import { lap14Report, trackFromPayload } from "../../lib/report/lap14";
import { type SolveStage, longSolveNote, solveElapsedSeconds, solveProgressText, stageForLapPhase } from "../../lib/solveProgress";
import Plot from "../../components/sim/Plot";
import StudioCockpit from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { LAP14_PANELS, lap14Inventory } from "./inventory";
import { useAuth } from "../../contexts/AuthContext";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { LAP14_VEHICLE } from "../../lib/v2/lap14Vehicle";
import { buildTrack } from "../../lib/v2/lap14Track";
import { loadPeakAt } from "../../lib/v2/lap14";
import { INK, LIME, MUTED, FAULT, limeLayout } from "../../lib/chartTheme";
import {
  CORNER_LABEL,
  LAP14_CORNERS,
  LapFailureKind,
  LapRunError,
  refusalAction,
  SYNC_RUN_LIMIT_S,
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

/**
 * The PDF export lives on this page since the report work landed (#116), rendered via
 * <PDFExport> below, so lap14.action.export_pdf is part of "everything on this page".
 */
const LAP14_HAS_EXPORT = true;

/**
 * What a run can do today, measured rather than assumed.
 *
 * A run is a job the page polls, not a request held open. That matters because
 * the studio's own proxy gives up on a held-open request at 30 s: Next's rewrite
 * proxy defaults to experimental.proxyTimeout 30000 ms and answers HTTP 500 with
 * the plain-text body "Internal Server Error" (next/dist/server/lib/router-utils/
 * proxy-request.js; measured 30.0 s through Next 15.5.29 on 2026-12-06, 30.46 s
 * in production the same day). A 14-DOF lap on the default 300 m track takes
 * about two minutes on the API instance in use (126.0 s and 117.5 s on
 * 2026-12-06, from the API's own log), which is why it is submitted and polled.
 *
 * The numbers this page used to quote (1210 m finishing in 96 s, 4000 m cut at
 * 103 s, on 2026-12-03) were measured on the earlier deployment, which allowed a
 * 300 s request, and no longer describe what this page can do.
 */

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

  // This page solves the backend's default car, not the workspace
  // vehicle, so the header names that car while the page is open.
  useEffect(() => {
    setPageVehicle({ name: LAP14_VEHICLE.name, version: LAP14_VEHICLE.version, note: LAP14_VEHICLE.note });
    return () => setPageVehicle(null);
  }, [setPageVehicle]);
  const [form, setForm] = useState<Form>(DEFAULT_FORM);
  const [result, setResult] = useState<Lap14Payload | null>(null);
  const [err, setErr] = useState<string | null>(null);
  // A quota refusal is not an input error: it carries an action, and 402 and 429 need
  // opposite ones. Kept apart from `err` so the page can offer the next step.
  const [refusal, setRefusal] = useState<{ kind: LapFailureKind; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  // The solver reports no progress, so the page shows the stage it is on and how
  // long it has waited. A two-minute lap otherwise looks like a stuck button.
  const [solveStartedAt, setSolveStartedAt] = useState<number | null>(null);
  const [solveStage, setSolveStage] = useState<SolveStage>("request");
  const [solveNow, setSolveNow] = useState<number>(() => Date.now());
  useEffect(() => {
    if (!busy) {
      setSolveStartedAt(null);
      return;
    }
    setSolveNow(Date.now());
    const timer = setInterval(() => setSolveNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [busy]);
  const solveElapsed = solveElapsedSeconds(solveStartedAt, solveNow);
  const solveNote = longSolveNote(solveElapsed);
  // What the API says when it had to restart this run after the server died
  // mid-solve. Shown, never swallowed: the customer's run was interrupted and
  // they are owed the sentence that says so.
  const [retryNote, setRetryNote] = useState<string | null>(null);
  const [bucket, setBucket] = useState(0);
  // View mode and pinning for this page. Neither touches the solver, so switching mode
  // never costs a run, and every panel stays mounted either way.
  const layers = useStudioLayers("14dof");
  const [activePanel, setActivePanel] = useState("lap14.panel.travel");
  const visibility = panelVisibility(layers.mode, LAP14_PANELS, layers.pinned, activePanel);

  const edit = (k: keyof Form, v: string) => setForm((f) => ({ ...f, [k]: v }));

  async function run() {
    setErr(null);
    setRefusal(null);
    const track = buildTrack(form);
    if ("error" in track) {
      setErr((track as { error: string }).error);
      return;
    }
    setSolveStage("request");
    setSolveStartedAt(Date.now());
    setRetryNote(null);
    setBusy(true);
    try {
      const res = await runLap14(
        fetchWithAuth as never,
        {
          ...track,
          solver_mode: "DYNAMIC_TRANSIENT_14DOF",
          tire_model: "DYNAMIC",
        },
        (phase, note) => {
          setSolveStage(stageForLapPhase(phase));
          setRetryNote(note ?? null);
        },
      );
      const tel = res.telemetry;
      if (!tel || channel(tel, "unsprung_travel_fl_mm").values.length === 0) {
        setResult(null);
        setErr("The run finished but returned no 14-DOF channels, so there is nothing to plot.");
      } else {
        setResult(res);
        const pb = peakTravelBucket(tel);
        setBucket(pb ?? 0);
      }
    } catch (e) {
      setResult(null);
      const message = e instanceof LapRunError || e instanceof Error ? e.message : "The run failed.";
      const kind = e instanceof LapRunError ? e.kind : null;
      // The inputs are untouched by a refusal: the form is never reset here, so the next attempt
      // starts from what the user typed. The button is restored by the finally below.
      if (kind && refusalAction(kind)) {
        setRefusal({ kind, message });
      } else {
        setErr(message);
      }
    } finally {
      setBusy(false);
    }
  }

  const tel = result?.telemetry;
  const meta = thinMeta(tel);
  // The track the finished run drove, read from the run's own channels. The
  // form is what the next run will use; it never describes the run on screen.
  const runTrack = useMemo(() => trackFromPayload(result), [result]);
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
      <StudioCockpit
        pageId="14dof"
        title="14-DOF lap"
        subtitle="Short lap on the 14-DOF transient model: unsprung travel, wheel load and body attitude"
        methodLabel="DYNAMIC_TRANSIENT_14DOF"
        status={{
          label: busy ? "Solving" : !result ? "No run" : result.lap_completed === false ? "Lap not completed" : "Run complete",
          tone: busy || !result ? "idle" : result.lap_completed === false ? "warn" : "ok",
        }}
        numbers={[
          {
            id: "lap14.number.lap_time",
            label: "Lap time",
            value: result?.total_time_s != null ? result.total_time_s.toFixed(2) : "\u2014",
            unit: "s",
          },
          {
            id: "lap14.number.top_speed",
            label: "Top speed",
            value: result?.max_speed_kmh != null ? result.max_speed_kmh.toFixed(1) : "\u2014",
            unit: "km/h",
          },
          {
            id: "lap14.number.track_length",
            label: "Track",
            value: runTrack ? runTrack.length.toFixed(0) : "\u2014",
            unit: "m",
          },
          {
            id: "lap14.number.outcome",
            label: "Outcome",
            value: !result ? "\u2014" : result.lap_completed === false ? "not completed" : result.lap_completed ? "completed" : "\u2014",
          },
        ]}
        primaryAction={{ label: busy ? "Running" : "Run 14-DOF lap", onClick: run, loading: busy, disabled: busy }}
        mode={layers.mode}
        onModeChange={layers.setMode}
        pinned={layers.pinned}
        onPin={layers.pin}
        inventory={lap14Inventory(LAP14_HAS_EXPORT)}
        footer={{}}
      >
        <div id="sim-report" className="space-y-6">
        <header className="space-y-1">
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

        <div role="note" className="rounded-xl border border-slate-400/30 bg-slate-300/5 p-3 text-sm text-slate-100 max-w-3xl">
          A run is a job the page polls, not one request held open, because the studio&apos;s own proxy ends a held-open request at 30 s (Next&apos;s rewrite-proxy default, measured at 30.0 s on 2026-12-06). A 14-DOF lap on the default 300 m track takes about two minutes on the API instance in use (126.0 s and 117.5 s on 2026-12-06, from the API&apos;s own log), so the page submits the run and polls it until it finishes. If it fails, the page shows the API&apos;s own error rather than calling every failure a solver failure; if the API instance stops mid-run, the page says that instead of waiting forever. This page will never show you part of a lap as if it were the lap.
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
          The track is a straight with one constant-radius corner on flat ground, built from the four numbers above. Give the corner the same start and end and the whole track is straight: the solver is asked for zero curvature everywhere, and roll and load split come back zero. It is a test track you define, not a surveyed circuit. The vehicle is the backend&apos;s lap-sim default car (800 kg). Its springs, anti-roll bars, aero, gearing and tyres are set by the backend and are not shown here, and the workspace vehicle is not used. The run starts from rest at the start line and accelerates down the first straight, so a lap time here is a standing-start lap and is not comparable with a flying-start quasi-steady lap from the ApexSim page.
        </p>
        <p className="text-xs max-w-3xl">
          <Link href="/docs/aero-model" className="text-signal hover:underline">
            What the aero model under this lap is built on -&gt;
          </Link>
          <span className="text-zinc-500">
            {" "}
            The downforce and drag on this lap come from a model whose sensitivities are assumed and
            whose declared domain the running code does not enforce. That page is the disclosure.
          </span>
        </p>
        <div className="flex flex-wrap gap-2 items-center">
          <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">
            {busy ? "Running" : "Run 14-DOF lap"}
          </button>
          <PDFExport
            fileName={runTrack ? `Lap14_${runTrack.length.toFixed(0)}m_run` : "Lap14"}
            disabled={busy}
            disabledReason="A lap is running. The export opens when it finishes."
            buildReport={() =>
              lap14Report({
                result,
                running: busy,
                knownLimits: KNOWN_LIMITS.map((l) => l.text),
              })
            }
          />
        </div>
        {busy && (
          <div role="status" aria-live="polite" data-testid="solve-progress" className="text-sm text-zinc-300 max-w-3xl space-y-1">
            <p className="font-mono">{solveProgressText(solveStage, solveElapsed)}</p>
            {retryNote && <p data-testid="solve-retry-note" className="text-xs text-zinc-300">{retryNote}</p>}
            {solveNote && <p data-testid="solve-progress-note" className="text-xs text-zinc-400">{solveNote}</p>}
          </div>
        )}
        {err && <div role="alert" className="text-sm text-rose-400 max-w-3xl">{err}</div>}
        {refusal && (
          <div
            role="alert"
            data-refusal-kind={refusal.kind}
            className="max-w-3xl rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200"
          >
            <p>{refusal.message}</p>
            {(() => {
              const action = refusalAction(refusal.kind);
              if (!action) return null;
              return (
                <div className="mt-2 flex items-center gap-3">
                  {action.href ? (
                    <a href={action.href} className="font-bold underline">
                      {action.label}
                    </a>
                  ) : (
                    <span>{action.label}</span>
                  )}
                  {action.dismisses && (
                    <button type="button" onClick={() => setRefusal(null)} className="underline">
                      Dismiss
                    </button>
                  )}
                </div>
              );
            })()}
          </div>
        )}

        {!result && !err && !busy && (
          <div className="rounded-xl border border-white/10 p-6 text-sm text-zinc-400 max-w-3xl">No run yet. Set a short track and run it to see unsprung travel, wheel load and the vehicle view.</div>
        )}

        {result && tel && travelPlot && loadPlot && (
          <section className="space-y-5" aria-live="polite">
            {busy && (
              <div role="status" data-testid="previous-run-note" className="rounded-xl border border-white/10 bg-white/5 p-3 text-sm text-zinc-300 max-w-3xl">
                Previous run{runTrack ? `, ${runTrack.length.toFixed(0)} m` : ""}. A lap is running now; nothing below changes until it finishes, and the export stays closed until then.
              </div>
            )}
            <div className="grid md:grid-cols-4 gap-3">
              {([
                ["Lap time", result.total_time_s != null ? `${result.total_time_s.toFixed(2)} s` : "not returned"],
                ["Top speed", result.max_speed_kmh != null ? `${result.max_speed_kmh.toFixed(1)} km/h` : "not returned"],
                ["Track", runTrack ? `${runTrack.length.toFixed(0)} m` : "not returned"],
                ["Outcome", result.lap_completed === false ? "lap not completed" : result.lap_completed ? "lap completed" : "not returned"],
              ] as [string, string][]).map(([t, v]) => (
                <div key={t} className="p-4 rounded-xl border border-white/10">
                  <div className={lbl}>{t}</div>
                  <div className="text-white text-lg font-semibold font-mono">{v}</div>
                </div>
              ))}
            </div>

            {result.model_assumptions?.tire_set && (
              <div role="note" data-testid="tyre-set-note" className="rounded-xl border border-slate-400/30 bg-slate-300/5 p-3 text-sm text-slate-100 max-w-3xl">
                <p>{result.model_assumptions.tire_set}</p>
                {result.model_assumptions.tire_calibration && (
                  <p data-testid="tyre-calibration-note" className="mt-1">{result.model_assumptions.tire_calibration}</p>
                )}
              </div>
            )}

            <div className={panelClassName(visibility, "lap14.panel.travel")}>
            <ChartCard
              title="Unsprung travel"
              dataLabel={`14-DOF solver, ${meta ? `${meta.kept_hz} Hz line` : "thinned line"}`}
              caption="Red diamonds are the exact solver extremes, taken from the full-rate record, not from the thinned line; the value is exact and the marker sits at its bucket, which is the closest the thinned line can place it. This is the hub height above its static position: negative is the hub below static, so the corner is loaded and the tyre squashed; positive is the hub above it, so the corner is unloaded."
            >
              <Plot data={travelPlot.data as never} layout={travelPlot.layout} style={{ width: "100%", height: 320 }} useResizeHandler />
            </ChartCard>

            </div>
            <div className={panelClassName(visibility, "lap14.panel.load")}>
            <ChartCard
              title="Wheel load"
              dataLabel="14-DOF solver, full-rate record"
              caption="Red diamonds mark each corner's exact peak load, placed at the full-rate sample where it happened, not at the nearest plotted point."
            >
              <Plot data={loadPlot.data as never} layout={loadPlot.layout} style={{ width: "100%", height: 300 }} useResizeHandler />
            </ChartCard>

            </div>
            <div className={panelClassName(visibility, "lap14.panel.attitude")}>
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
            </div>
            <PanelChips
              panels={LAP14_PANELS}
              activeId={activePanel}
              pinned={layers.pinned}
              onShow={setActivePanel}
              onPin={layers.pin}
              variant="in-card"
              caption="Panels: every chart on this page stays mounted; this only decides which are on screen."
            />
            {meta && <p className="text-xs text-zinc-500 max-w-3xl">Travel lines show every {meta.factor}th sample of the {meta.source_hz} Hz record. The red peak markers come from the full-rate record, so a thinned line never hides a peak.</p>}
          </section>
        )}
        </div>
      </StudioCockpit>
    </PlanGate>
  );
}
