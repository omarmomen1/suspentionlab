"use client";
import { useState, Suspense, useRef, useEffect } from "react";
import dynamic from "next/dynamic";
import {
  Settings2, Activity, AlertTriangle, Activity as Pulse, Zap
} from "lucide-react";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useAuth } from "../../contexts/AuthContext";

import Plot from "../../components/sim/Plot";
import SessionEndedNotice from "../../components/sim/SessionEndedNotice";
import { problemFromResponse, problemFromThrown, networkProblem, isNetworkFailure, asProblem, isSessionProblem, isAccessProblem } from "../../lib/apiProblem";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { LIME, MUTED } from "../../lib/chartTheme";
import { ACTIVE_PANELS as PANELS, ACTIVE_INVENTORY as INVENTORY } from "./inventory";
import { hoverLabel } from "../../components/sim/theme";
import { cornerBasisNotice, springRateHint, wheelRateNPerM } from "../../lib/activeBasis";
import { springRateLabel } from "../../lib/springRateAxis";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");

const DARK_BASE = {
  paper_bgcolor: "transparent",
  plot_bgcolor:  "transparent",
  font:          { color: "#666", size: 11, family: "Inter, monospace" },
  xaxis:         { color: "#444", gridcolor: "#161618", zerolinecolor: "#2a2a2a", tickfont: { color: "#555", size: 10 } },
  yaxis:         { color: "#444", gridcolor: "#161618", zerolinecolor: "#2a2a2a", tickfont: { color: "#555", size: 10 } },
  legend:        { font: { color: "#777", size: 10 }, bgcolor: "rgba(0,0,0,0)", orientation: "h" as const, y: -0.15 },
  margin:        { l: 58, r: 18, t: 32, b: 55 },
  autosize:      true,
  hoverlabel:    hoverLabel({ bgcolor: "#0d0d0f", bordercolor: "#333", font: { color: "#ccc", size: 11 } }),
};

function darkLayout(overrides: Record<string, unknown> = {}) {
  return { ...DARK_BASE, ...overrides };
}

type Status = "good" | "warn" | "bad" | "neutral";

function KPICard({ label, value, unit, sub, status = "neutral" }: { label: string; value: number | string; unit?: string; sub?: string; status?: Status; }) {
  const colours: Record<Status, string> = { good: "text-signal", warn: "text-zinc-200", bad: "text-red-400", neutral: "text-white" };
  const borders: Record<Status, string> = { good: "border-signal/30 bg-signal/5", warn: "border-white/20 bg-white/5", bad: "border-red-900/40 bg-red-950/10", neutral: "border-line" };
  return (
    <div className={`bg-[#141416] border ${borders[status]} rounded-xl p-3 flex flex-col gap-0.5`}>
      <span className="text-xs font-bold tracking-[0.16em] text-zinc-300 uppercase">{label}</span>
      <span className={`text-[1.1rem] font-bold font-mono leading-tight ${colours[status]}`}>
        {typeof value === "number" ? value.toFixed(3) : value}
        {unit && <span className="text-xs font-normal text-zinc-300 ml-1">{unit}</span>}
      </span>
      {sub && <span className="text-xs text-zinc-300 leading-tight mt-0.5">{sub}</span>}
    </div>
  );
}

function ParamSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <h3 className="text-xs font-bold text-zinc-300 uppercase tracking-[0.16em] pb-1.5 border-b border-line-soft">
        {title}
      </h3>
      {children}
    </div>
  );
}

function ParameterInput({ label, val, unit, step = 1, min, hint, onChange }: { label: string; val: number; unit: string; step?: number; min?: number; hint?: string; onChange: (v: number) => void; }) {
  const inputId = `active-param-${label.toLowerCase().replace(/[^a-z0-9]/g, "-")}`;
  return (
    <div className="space-y-0.5">
      <div className="flex justify-between items-center gap-2">
        <label htmlFor={inputId} className="text-xs text-gray-400 flex-1 min-w-0 leading-tight">{label}</label>
        <div className="relative shrink-0">
          <input id={inputId} aria-label={`${label} (${unit})`} type="number" step={step} value={val} min={min} onChange={(e) => onChange(Number(e.target.value))}
            className="bg-[#0d0d0d] border border-line text-xs rounded-lg px-2 py-1.5 text-white w-28 text-right pr-9 focus:outline-none focus:border-signal/60 focus:ring-1 focus:ring-signal/15 transition-all"
          />
          <span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-400 pointer-events-none">{unit}</span>
        </div>
      </div>
      {hint && <p className="text-xs leading-snug text-zinc-500">{hint}</p>}
    </div>
  );
}

function PlotBox({ children }: { children: React.ReactNode }) {
  return <div className="flex-1 min-w-0 min-h-0 relative">{children}</div>;
}

interface ActiveResults {
  error?: boolean;
  message?: string;
  passive_rms_accel?: number;
  active_rms_accel?: number;
  time?: number[];
  active_ddz_s?: number[];
  passive_ddz_s?: number[];
  active_susp_travel?: number[];
  passive_susp_travel?: number[];
}

function ActiveSuspensionDashboard() {
  const { fetchWithAuth } = useAuth();
  const [isRunning, setIsRunning] = useState(false);
  const [results, setResults] = useState<ActiveResults | null>(null);
  const [runAt, setRunAt] = useState<string | null>(null);
  const layers = useStudioLayers("active");
  const deck = usePanelDeck(layers, PANELS);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    };
  }, []);

  const [params, setParams, history] = useUndoRedo({
    c_sky: 4000.0,
    c_min: 500.0,
    m_s: 300.0,
    m_u: 35.0,
    k_s: 25000.0,
    k_t: 200000.0,
    MR: 0.85,
    bump_height: 0.05
  });

  const runSimulation = async () => {
    if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    setIsRunning(true);
    setResults(null);
    try {
      const payload = {
        params: { m_s: params.m_s, m_u: params.m_u, k_s: params.k_s, k_t: params.k_t, MR: params.MR, c_sky: params.c_sky, c_min: params.c_min },
        bump_height: params.bump_height
      };
      const res = await fetchWithAuth("/api/v1/simulate/active", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        setResults({ error: true, ...problemFromResponse(res, body, "Simulation failed") });
        setIsRunning(false);
        return;
      }
      const data = await res.json();
      
      if (data.job_id) {
        const jobId = data.job_id;
        const startTime = Date.now();
        pollTimerRef.current = setInterval(async () => {
          if (Date.now() - startTime > 30000) {
            if (pollTimerRef.current) clearInterval(pollTimerRef.current);
            setResults({ error: true, message: "Simulation timed out after 30s." });
            setIsRunning(false);
            return;
          }
          try {
            const pollRes = await fetchWithAuth(`/api/v1/jobs/${jobId}`);
            const pollData = await pollRes.json();
            const isSuccess = pollData.status === "COMPLETED" || pollData.status === "COMPLETED_WITH_WARNINGS" || pollData.status === "COMPLETED_VALID";
            if (isSuccess) {
                if (pollTimerRef.current) clearInterval(pollTimerRef.current);
                setResults(pollData.result); setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));
                setIsRunning(false);
            } else if (pollData.status === "FAILED" || pollData.status === "FAILED_NUMERICAL" || pollData.status === "FAILED_INPUT" || pollData.status === "CANCELED") {
                if (pollTimerRef.current) clearInterval(pollTimerRef.current);
                setResults({ error: true, message: pollData.error || "Simulation failed." });
                setIsRunning(false);
            }
          } catch (e) {
                if (pollTimerRef.current) clearInterval(pollTimerRef.current);
                setResults({ error: true, message: String(e) });
                setIsRunning(false);
          }
        }, 1000);
      } else {
        setResults(data); setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));
        setIsRunning(false);
      }
    } catch (err) {
      setResults({ error: true, ...(isNetworkFailure(err) ? networkProblem() : problemFromThrown(err, "Simulation failed")) });
      setIsRunning(false);
    }
  };

  let comfort_improvement = 0;
  if (results && !results.error && typeof results.passive_rms_accel === 'number' && typeof results.active_rms_accel === 'number') {
    comfort_improvement = ((results.passive_rms_accel - results.active_rms_accel) / Math.max(results.passive_rms_accel, 1e-6)) * 100;
  }

  const hasResults = results && !results.error;
  const r = results;

  const num = (v: number | undefined) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(3) : null);
  const numbers: CockpitNumber[] = hasResults && r ? [
    ...(num(r.passive_rms_accel) ? [{ id: "active.number.passive", label: "Passive RMS accel", value: num(r.passive_rms_accel) as string, unit: "m/s²", tone: "plain" as const }] : []),
    ...(num(r.active_rms_accel) ? [{ id: "active.number.active", label: "Active RMS accel", value: num(r.active_rms_accel) as string, unit: "m/s²" }] : []),
    ...(typeof r.passive_rms_accel === "number" && typeof r.active_rms_accel === "number" ? [{ id: "active.number.improvement", label: "Comfort improvement", value: comfort_improvement.toFixed(1), unit: "%", tone: (comfort_improvement > 0 ? "ok" : "plain") as "ok" | "plain" }] : []),
  ] : [];

  const rows = [
    { label: "Skyhook gain", value: String(params.c_sky), unit: "Ns/m" },
    { label: "MR base damping", value: String(params.c_min), unit: "Ns/m" },
    { label: "Sprung mass (per corner)", value: String(params.m_s), unit: "kg" },
    { label: "Unsprung mass (per corner)", value: String(params.m_u), unit: "kg" },
    { label: springRateLabel("seat"), value: String(params.k_s), unit: "N/m" },
    { label: "Wheel rate", value: wheelRateNPerM(params.k_s, params.MR).toFixed(1), unit: "N/m" },
    { label: "Tire stiffness", value: String(params.k_t), unit: "N/m" },
    { label: "Motion ratio", value: String(params.MR) },
    { label: "Bump height", value: String(params.bump_height), unit: "m" },
  ];

  const chart = (title: string, y1: number[] | undefined, y2: number[] | undefined, yTitle: string, scale = 1) => (
    <div className="h-[320px] min-w-0">
      <Plot
        data={[
          { x: r?.time, y: (y1 ?? []).map((v) => v * scale), type: "scatter", mode: "lines", name: "Skyhook Active", line: { color: LIME, width: 2 } },
          { x: r?.time, y: (y2 ?? []).map((v) => v * scale), type: "scatter", mode: "lines", name: "Passive Baseline", line: { color: MUTED, width: 1.5, dash: "dot" } },
        ]}
        layout={darkLayout({ title: { text: title, font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#444", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: yTitle, font: { color: "#444", size: 10 } } } })}
        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: false }}
      />
    </div>
  );
  const panels = hasResults && r ? [
    { item: PANELS[0], body: chart("Body Acceleration (z̈_s)", r.active_ddz_s, r.passive_ddz_s, "Acceleration (m/s²)") },
    { item: PANELS[1], body: chart("Suspension Travel", r.active_susp_travel, r.passive_susp_travel, "Travel (mm)", 1000) },
  ] : [];

  return (
    <StudioShell
      pageId="active"
      title="Active Suspension"
      subtitle="Semi-Active Skyhook Control Strategy"
      methodLabel="Skyhook, MR damper"
      status={isRunning ? { label: "Solving", tone: "idle" } : results?.error ? { label: "Failed", tone: "idle" } : hasResults ? { label: "Run complete", tone: "ok" } : { label: "Not run", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Run Skyhook", onClick: runSimulation, loading: isRunning }}
      onUndo={history.canUndo ? history.undo : undefined}
      onRedo={history.canRedo ? history.redo : undefined}
      onReset={history.reset}
      leftCards={
        <VerdictRail
          status={isRunning ? "RUNNING" : results?.error ? "FAILED" : "NOT_RUN"}
          statusLabel={hasResults ? "Run complete" : undefined}
          heroes={hasResults && r ? [
            { label: "Comfort improvement", value: typeof r.passive_rms_accel === "number" && typeof r.active_rms_accel === "number" ? comfort_improvement : null, unit: "%", decimals: 1 },
          ] : []}
        >
          <p data-testid="active-scope-note" className="text-xs leading-relaxed text-gray-400">
            Simulation output only: the Skyhook response is model output, not a measurement. No measured
            damper or vehicle data backs these numbers.
          </p>
        </VerdictRail>
      }
      cockpitEmpty="No numbers yet. Run Skyhook to fill the cockpit."
      numbersColumn={{ rows, title: "Numbers" }}
      footer={{ runAt, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <StudioCard title="Parameters" testId="active-parameters">
          <p className="mb-3 text-xs leading-relaxed text-zinc-400" data-testid="active-corner-basis">
            {cornerBasisNotice(params.m_s, params.m_u)}
          </p>
          <div className="grid gap-5 md:grid-cols-3">
            <ParamSection title="Skyhook Controller">
              <ParameterInput label="Skyhook Gain" val={params.c_sky} unit="Ns/m" step={100} onChange={(v) => setParams({ ...params, c_sky: v })} />
              <ParameterInput label="MR Base Damping" val={params.c_min} unit="Ns/m" step={50} onChange={(v) => setParams({ ...params, c_min: v })} />
            </ParamSection>
            <ParamSection title="Physical Plant">
              <ParameterInput label="Sprung Mass (per corner)" val={params.m_s} unit="kg" onChange={(v) => setParams({ ...params, m_s: v })} />
              <ParameterInput label="Unsprung Mass (per corner)" val={params.m_u} unit="kg" onChange={(v) => setParams({ ...params, m_u: v })} />
              <ParameterInput label="Spring Rate (at seat)" val={params.k_s} unit="N/m" step={500} hint={springRateHint(params.k_s, params.MR)} onChange={(v) => setParams({ ...params, k_s: v })} />
              <ParameterInput label="Tire Stiffness" val={params.k_t} unit="N/m" step={5000} onChange={(v) => setParams({ ...params, k_t: v })} />
              <ParameterInput label="Motion Ratio" val={params.MR} unit="" step={0.05} onChange={(v) => setParams({ ...params, MR: v })} />
            </ParamSection>
            <ParamSection title="Input">
              <ParameterInput label="Bump Height" val={params.bump_height} unit="m" step={0.01} onChange={(v) => setParams({ ...params, bump_height: v })} />
            </ParamSection>
          </div>
        </StudioCard>
        {isRunning && <div role="status" className="rounded border border-hairline bg-panel px-3 py-2 text-sm text-gray-300">Simulating controller...</div>}
        {results?.error && (isSessionProblem(asProblem(results)) || isAccessProblem(asProblem(results))) && (
          <SessionEndedNotice problem={results} />
        )}
        {results?.error && !(isSessionProblem(asProblem(results)) || isAccessProblem(asProblem(results))) && (
          <div role="alert" className="rounded border border-fault/50 bg-panel px-3 py-2">
            <p className="text-sm font-semibold text-fault">Simulation Error</p>
            <pre className="mt-1 whitespace-pre-wrap font-mono text-xs text-gray-300">{results.message as string}</pre>
          </div>
        )}
        {hasResults && panels.length > 0 && <div id="sim-report"><PanelDeck layers={layers} deck={deck} panels={panels} /></div>}
      </div>
    </StudioShell>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="h-full flex items-center justify-center text-zinc-300 text-sm">Loading environment…</div>}>
      <ActiveSuspensionDashboard />
    </Suspense>
  );
}
