"use client";
import { useState, Suspense, useRef, useEffect } from "react";
import dynamic from "next/dynamic";
import {
  Settings2, Activity, AlertTriangle, Activity as Pulse, Zap
} from "lucide-react";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useAuth } from "../../contexts/AuthContext";

import Plot from "../../components/sim/Plot";
const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const DARK_BASE = {
  paper_bgcolor: "transparent",
  plot_bgcolor:  "transparent",
  font:          { color: "#666", size: 11, family: "Inter, monospace" },
  xaxis:         { color: "#444", gridcolor: "#161618", zerolinecolor: "#2a2a2a", tickfont: { color: "#555", size: 10 } },
  yaxis:         { color: "#444", gridcolor: "#161618", zerolinecolor: "#2a2a2a", tickfont: { color: "#555", size: 10 } },
  legend:        { font: { color: "#777", size: 10 }, bgcolor: "rgba(0,0,0,0)", orientation: "h" as const, y: -0.15 },
  margin:        { l: 58, r: 18, t: 32, b: 55 },
  autosize:      true,
  hoverlabel:    { bgcolor: "#0d0d0f", bordercolor: "#333", font: { color: "#ccc", size: 11 } },
};

function darkLayout(overrides: Record<string, unknown> = {}) {
  return { ...DARK_BASE, ...overrides };
}

type Status = "good" | "warn" | "bad" | "neutral";

function KPICard({ label, value, unit, sub, status = "neutral" }: { label: string; value: number | string; unit?: string; sub?: string; status?: Status; }) {
  const colours: Record<Status, string> = { good: "text-signal", warn: "text-zinc-200", bad: "text-red-400", neutral: "text-white" };
  const borders: Record<Status, string> = { good: "border-signal/30 bg-signal/5", warn: "border-white/20 bg-white/5", bad: "border-red-900/40 bg-red-950/10", neutral: "border-[#252525]" };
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
      <h3 className="text-xs font-bold text-zinc-300 uppercase tracking-[0.16em] pb-1.5 border-b border-[#1e1e1e]">
        {title}
      </h3>
      {children}
    </div>
  );
}

function ParameterInput({ label, val, unit, step = 1, min, onChange }: { label: string; val: number; unit: string; step?: number; min?: number; onChange: (v: number) => void; }) {
  const inputId = `active-param-${label.toLowerCase().replace(/[^a-z0-9]/g, "-")}`;
  return (
    <div className="flex justify-between items-center gap-2">
      <label htmlFor={inputId} className="text-xs text-gray-400 flex-1 min-w-0 leading-tight">{label}</label>
      <div className="relative shrink-0">
        <input id={inputId} aria-label={`${label} (${unit})`} type="number" step={step} value={val} min={min} onChange={(e) => onChange(Number(e.target.value))}
          className="bg-[#0d0d0d] border border-[#252525] text-xs rounded-lg px-2 py-1.5 text-white w-28 text-right pr-9 focus:outline-none focus:border-signal/60 focus:ring-1 focus:ring-signal/15 transition-all"
        />
        <span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-400 pointer-events-none">{unit}</span>
      </div>
    </div>
  );
}

function PlotBox({ children }: { children: React.ReactNode }) {
  return <div className="flex-1 min-w-0 min-h-0 relative h-[320px] md:h-auto">{children}</div>;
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
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    };
  }, []);

  const [params, setParams] = useUndoRedo({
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
      const data = await res.json();
      if (!res.ok) {
        setResults({ error: true, message: data.message ?? data.detail ?? "Simulation failed" });
        setIsRunning(false);
        return;
      }
      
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
                setResults(pollData.result);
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
        setResults(data);
        setIsRunning(false);
      }
    } catch (err) {
      setResults({ error: true, message: String(err) });
      setIsRunning(false);
    }
  };

  let comfort_improvement = 0;
  if (results && !results.error && typeof results.passive_rms_accel === 'number' && typeof results.active_rms_accel === 'number') {
    comfort_improvement = ((results.passive_rms_accel - results.active_rms_accel) / Math.max(results.passive_rms_accel, 1e-6)) * 100;
  }

  const hasResults = results && !results.error;
  const r = results;

  return (
    <div className="h-full flex flex-col p-5 pt-3 gap-3 min-h-0">
      <div className="flex items-center justify-between shrink-0 pb-3 border-b border-[#1e1e1e]">
        <div className="flex flex-col">
          <span className="text-xs font-bold tracking-[0.25em] text-signal uppercase">Semi-Active Skyhook Control Strategy</span>
          <h1 className="text-2xl font-semibold tracking-tight text-white leading-tight">Active Suspension</h1>
        </div>

        <div className="flex items-center gap-2">
          <button onClick={runSimulation} disabled={isRunning}
            className={`px-5 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition-colors ${isRunning ? "bg-[#222] text-zinc-400 cursor-not-allowed" : "bg-signal text-carbon border border-signal hover:bg-[#d6f56e]"}`}>
            {isRunning ? <><div className="w-3 h-3 border border-gray-600 border-t-gray-300 rounded-full animate-spin" />Solving…</> : <><Zap size={13} fill="currentColor" /> Run Skyhook</>}
          </button>
        </div>
      </div>

      <div className="flex flex-col md:flex-row flex-1 gap-4 overflow-y-auto md:overflow-hidden min-h-0">
        <div className="w-full md:w-60 shrink-0 bg-[#111113] border border-[#1e1e1e] rounded-xl overflow-y-auto custom-scrollbar">
          <div className="px-4 py-3 border-b border-[#1e1e1e] sticky top-0 bg-[#0d0d0f] z-10"><h2 className="text-xs font-semibold text-gray-300 flex items-center gap-2"><Settings2 size={13} className="text-signal" /> Parameters</h2></div>
          <div className="p-4 space-y-5">
            <ParamSection title="Skyhook Controller">
              <ParameterInput label="Skyhook Gain" val={params.c_sky} unit="Ns/m" step={100} onChange={(v) => setParams({ ...params, c_sky: v })} />
              <ParameterInput label="MR Base Damping" val={params.c_min} unit="Ns/m" step={50} onChange={(v) => setParams({ ...params, c_min: v })} />
            </ParamSection>
            <ParamSection title="Physical Plant">
              <ParameterInput label="Sprung Mass" val={params.m_s} unit="kg" onChange={(v) => setParams({ ...params, m_s: v })} />
              <ParameterInput label="Unsprung Mass" val={params.m_u} unit="kg" onChange={(v) => setParams({ ...params, m_u: v })} />
              <ParameterInput label="Spring Rate" val={params.k_s} unit="N/m" step={500} onChange={(v) => setParams({ ...params, k_s: v })} />
              <ParameterInput label="Tire Stiffness" val={params.k_t} unit="N/m" step={5000} onChange={(v) => setParams({ ...params, k_t: v })} />
              <ParameterInput label="Motion Ratio" val={params.MR} unit="" step={0.05} onChange={(v) => setParams({ ...params, MR: v })} />
            </ParamSection>
            <ParamSection title="Input">
              <ParameterInput label="Bump Height" val={params.bump_height} unit="m" step={0.01} onChange={(v) => setParams({ ...params, bump_height: v })} />
            </ParamSection>
          </div>
        </div>

        <div className="flex-1 flex flex-col gap-3 min-w-0 overflow-hidden">
          {!results && !isRunning && (
            <div className="flex-1 min-h-[260px] bg-[#111113] border border-[#1e1e1e] rounded-xl flex flex-col items-center justify-center gap-4">
              <div className="w-16 h-16 rounded-2xl bg-signal/5 border border-signal/10 flex items-center justify-center"><Activity size={32} strokeWidth={1} className="text-signal/40" /></div>
              <div className="text-center"><p className="text-sm font-semibold text-gray-400 mb-1">Configure parameters and click <span className="text-signal">Run Skyhook</span></p><p className="text-xs text-zinc-300">Semi-Active MR Damper Control</p></div>
            </div>
          )}

          {isRunning && (
            <div className="flex-1 min-h-[260px] bg-[#111113] border border-[#1e1e1e] rounded-xl flex flex-col items-center justify-center gap-4">
              <div className="w-10 h-10 border-2 border-signal/20 border-t-signal rounded-full animate-spin" />
              <div className="text-center"><p className="text-sm font-medium text-gray-400 mb-1">Simulating Controller…</p></div>
            </div>
          )}

          {results?.error && (
            <div className="flex-1 min-h-[260px] bg-[#111113] border border-red-900/30 rounded-xl flex flex-col items-center justify-center gap-3">
              <AlertTriangle size={44} className="text-red-500 opacity-60" /><p className="text-sm font-semibold text-red-400">Simulation Error</p>
              <pre className="text-xs text-red-600/70 max-w-sm text-center font-mono bg-red-950/30 px-4 py-2 rounded-lg border border-red-900/20 whitespace-pre-wrap">{results.message as string}</pre>
            </div>
          )}

          {hasResults && r && (
            <div id="sim-report" className="flex flex-col gap-3 flex-1 md:overflow-hidden md:min-h-0">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 shrink-0">
                {typeof r.passive_rms_accel === "number" && <KPICard label="Passive RMS Accel" value={r.passive_rms_accel} unit="m/s²" status="neutral" />}
                {typeof r.active_rms_accel === "number" && <KPICard label="Active RMS Accel" value={r.active_rms_accel} unit="m/s²" status="good" />}
                {typeof r.passive_rms_accel === "number" && typeof r.active_rms_accel === "number" && <KPICard label="Comfort Improvement" value={comfort_improvement} unit="%" status={comfort_improvement > 0 ? "good" : "bad"} />}
              </div>

              <div className="flex gap-1.5 shrink-0">
                <button className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-signal text-carbon border border-signal">
                  <Pulse size={12} /> Time Domain Control Response
                </button>
              </div>

              <div className="flex-1 min-h-[260px] bg-[#111113] border border-[#1e1e1e] rounded-xl overflow-hidden md:min-h-0">
                <div className="grid grid-cols-1 grid-rows-2 md:h-full gap-px bg-[#181818]">
                  <PlotBox>
                    <Plot
                      data={[
                        { x: r.time, y: r.active_ddz_s, type: "scatter", mode: "lines", name: "Skyhook Active", line: { color: "#C8F04B", width: 2 } },
                        { x: r.time, y: r.passive_ddz_s, type: "scatter", mode: "lines", name: "Passive Baseline", line: { color: "#A1A1AA", width: 1.5, dash: "dot" } }
                      ]}
                      layout={darkLayout({ title: { text: "Body Acceleration (z̈_s)", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#444", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Acceleration (m/s²)", font: { color: "#444", size: 10 } } } })}
                      useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: false }}
                    />
                  </PlotBox>
                  <PlotBox>
                    <Plot
                      data={[
                        { x: r.time, y: r.active_susp_travel?.map((v: number) => v * 1000) || [], type: "scatter", mode: "lines", name: "Skyhook Active", line: { color: "#C8F04B", width: 2 } },
                        { x: r.time, y: r.passive_susp_travel?.map((v: number) => v * 1000) || [], type: "scatter", mode: "lines", name: "Passive Baseline", line: { color: "#A1A1AA", width: 1.5, dash: "dot" } }
                      ]}
                      layout={darkLayout({ title: { text: "Suspension Travel", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#444", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Travel (mm)", font: { color: "#444", size: 10 } } } })}
                      useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: false }}
                    />
                  </PlotBox>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="h-full flex items-center justify-center text-zinc-300 text-sm">Loading environment…</div>}>
      <ActiveSuspensionDashboard />
    </Suspense>
  );
}
