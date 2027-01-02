"use client";

import { useState, Suspense } from "react";
import { AlertTriangle } from "lucide-react";
import SessionEndedNotice from "../../components/sim/SessionEndedNotice";
import { problemFromResponse, problemFromThrown, networkProblem, isNetworkFailure, isSessionProblem, isAccessProblem, type ApiProblem } from "../../lib/apiProblem";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import ParamInput, { ParamGroup } from "../../components/studio/analysis/ParamInput";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { DURABILITY_INVENTORY, DURABILITY_PANELS } from "../../components/studio/inventories-setup-analysis";
import { CockpitNumber, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useAuth } from "../../contexts/AuthContext";
import { springRateLabel } from "../../lib/springRateAxis";
import { runWasNotStarted, verdictStatusFor } from "../../lib/runRefusal";

/** The durability model converts with k_w = k_s * MR^2 (physics/quarter_car.py:220), so this is a seat rate. */
export const DURABILITY_SPRING_RATE_LABEL = springRateLabel("seat");

const ROAD_CLASSES = [
  { value: "A", label: "A — Perfect Highway",    desc: "Motorway, brand-new asphalt" },
  { value: "B", label: "B — Good Highway",       desc: "Well-maintained national road" },
  { value: "C", label: "C — Average Road",       desc: "Typical city road, some potholes" },
  { value: "D", label: "D — Poor Road",          desc: "Old urban road, frequent defects" },
  { value: "E", label: "E — Very Poor Road",     desc: "Unmaintained rural track" },
  { value: "F", label: "F — Off-Road Track",     desc: "Gravel/dirt track" },
  { value: "G", label: "G — Rough Off-Road",     desc: "Rocky terrain, heavy off-road" },
  { value: "H", label: "H — Extreme Terrain",    desc: "Extreme conditions" },
];

interface ComponentLife {
  name: string;
  display_name: string;
  life_index: number;
  life_index_label: string;
  /** @deprecated alias of life_index */
  life_km: number;
  life_label: string;
  condition: string;
  condition_color: string;
}

interface DurabilityResult {
  road_class: string;
  road_label: string;
  speed_kph: number;
  rms_body_accel: number;
  rms_body_accel_wk: number;
  vdv: number;
  peak_susp_travel_mm: number;
  rms_susp_travel_mm: number;
  rms_tire_load_n: number;
  durability_score: number;
  comfort_rating: string;
  iso_2631_class: string;
  components: ComponentLife[];
  summary: string;
  worst_component: string;
  best_range_index: number;
  /** @deprecated alias of best_range_index */
  best_range_km: number;
  life_index_disclaimer?: string;
}

const DEFAULT_PARAMS = { m_s: 300, m_u: 35, k_s: 25000, c: 2050, k_t: 200000, MR: 0.85 };

const fmt = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
// A condition the backend flags as worn is a limit breach: red. Everything else lime.
const isWorn = (condition: string) => /poor|worn|critical|replace|fail/i.test(condition);

function ScoreGauge({ score }: { score: number }) {
  const color = score < 40 ? "#ef4444" : "#C8F04B";
  const strokeDashoffset = 440 - (440 * score) / 100;
  return (
    <div className="relative flex h-36 w-36 items-center justify-center">
      <svg className="absolute inset-0 -rotate-90" width="144" height="144" viewBox="0 0 144 144">
        <circle cx="72" cy="72" r="62" fill="none" stroke="#1a1a1a" strokeWidth="10" />
        <circle
          cx="72" cy="72" r="62" fill="none"
          stroke={color} strokeWidth="10" strokeLinecap="round"
          strokeDasharray="440" strokeDashoffset={strokeDashoffset}
          style={{ transition: "stroke-dashoffset 1s ease, stroke 0.5s ease" }}
        />
      </svg>
      <div className="z-10 text-center">
        <div className="text-3xl font-black" style={{ color }}>{score}</div>
        <div className="text-xs font-medium text-zinc-300">/ 100</div>
      </div>
    </div>
  );
}

function DurabilityDashboard() {
  const { fetchWithAuth } = useAuth();
  const [roadClass, setRoadClass] = useState("C");
  const [speed, setSpeed] = useState(80);
  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo(DEFAULT_PARAMS);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<DurabilityResult | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [ranAt, setRanAt] = useState<string | null>(null);
  const layers = useStudioLayers("durability");
  const [activePanel, setActivePanel] = useState(DURABILITY_PANELS[0].id);

  const selectedRoad = ROAD_CLASSES.find(r => r.value === roadClass)!;

  const handleAnalyze = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const resp = await fetchWithAuth("/api/v1/simulate/durability", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ road_class: roadClass, speed_kph: speed, ...params }),
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => null);
        // A refused run was never analysed, so the alert must not say the analysis failed. The
        // server's own sentence is kept; only the fallback title changes.
        const refused = runWasNotStarted({ status: resp.status, message: JSON.stringify(d ?? {}) });
        setError(problemFromResponse(resp, d, refused ? "Run not started" : "Analysis failed"));
        return;
      }
      setResult(await resp.json());
      setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
    } catch (e: unknown) {
      setError(isNetworkFailure(e) ? networkProblem() : problemFromThrown(e, "Analysis failed"));
    } finally {
      setLoading(false);
    }
  };

  const numbers: CockpitNumber[] = result ? [
    ...(finite(result.durability_score) ? [{ id: "durability.number.score", label: "Durability index", value: fmt(result.durability_score, 0), unit: "/100", tone: result.durability_score < 40 ? "bad" as const : "ok" as const }] : []),
    ...(result.comfort_rating ? [{ id: "durability.number.comfort", label: "Comfort rating", value: result.comfort_rating, hint: result.iso_2631_class }] : []),
    ...(finite(result.vdv) ? [{ id: "durability.number.vdv", label: "Vibration dose value", value: fmt(result.vdv, 3), unit: "m/s1.75" }] : []),
    ...(finite(result.best_range_index) ? [{ id: "durability.number.limiting", label: "Limiting component index", value: result.best_range_index >= 1000 ? `${fmt(result.best_range_index / 1000, 0)}k` : fmt(result.best_range_index, 0), hint: result.worst_component }] : []),
  ] : [];

  const rows = result ? [
    ...(finite(result.rms_body_accel_wk) ? [{ label: "Body accel, Wk-weighted", value: fmt(result.rms_body_accel_wk, 3), unit: "m/s2" }] : []),
    ...(finite(result.rms_body_accel) ? [{ label: "RMS body accel", value: fmt(result.rms_body_accel, 4), unit: "m/s2" }] : []),
    ...(finite(result.rms_susp_travel_mm) ? [{ label: "RMS suspension travel", value: fmt(result.rms_susp_travel_mm, 2), unit: "mm" }] : []),
    ...(finite(result.peak_susp_travel_mm) ? [{ label: "Peak suspension travel", value: fmt(result.peak_susp_travel_mm, 2), unit: "mm" }] : []),
    ...(finite(result.rms_tire_load_n) ? [{ label: "RMS tire load", value: fmt(result.rms_tire_load_n, 1), unit: "N" }] : []),
    ...(result.iso_2631_class ? [{ label: "ISO 2631-1 class", value: result.iso_2631_class }] : []),
    { label: "Road class", value: `ISO 8608 ${result.road_class}` },
    { label: "Speed", value: fmt(result.speed_kph, 0), unit: "km/h" },
    { label: "Sprung mass", value: fmt(params.m_s, 0), unit: "kg" },
    { label: DURABILITY_SPRING_RATE_LABEL, value: fmt(params.k_s, 0), unit: "N/m" },
    { label: "Damping", value: fmt(params.c, 0), unit: "Ns/m" },
  ] : [];

  const visibility = panelVisibility(layers.mode, DURABILITY_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  return (
    <StudioShell
      pageId="durability"
      title="Road durability"
      subtitle="ISO 8608 road profiles, fatigue index, ISO 2631-1 comfort"
      methodLabel="ISO 8608 + 2631-1"
      status={{ label: loading ? "Working" : error ? "Failed" : result ? "Computed" : "Not run", tone: loading ? "idle" : error ? "bad" : result ? "ok" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: `Analyze on class ${roadClass}`, onClick: handleAnalyze, loading }}
      onUndo={canUndo ? undo : undefined}
      onRedo={canRedo ? redo : undefined}
      onReset={reset}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <VerdictRail
            status={loading ? "RUNNING" : error ? verdictStatusFor(error) : result ? "OK" : "NOT_RUN"}
            statusLabel={loading ? "Working" : error ? "Failed" : result ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="/simulate/durability"
          >
            <p data-testid="durability-scope-note" className="text-xs leading-relaxed text-gray-400">
              Quarter-car response over an ISO 8608 road class with Palmgren-Miner cumulative damage as a
              relative index. Ranking only, not a predicted service life.
            </p>
            {result?.summary && (
              <p className="mt-3 text-xs leading-relaxed text-gray-300" data-testid="durability-summary">{result.summary}</p>
            )}
            {error && (isSessionProblem(error) || isAccessProblem(error)) && (
              <SessionEndedNotice problem={error} className="mt-3" />
            )}
            {error && !(isSessionProblem(error) || isAccessProblem(error)) && (
              <p role="alert" className="mt-3 text-xs leading-snug text-red-300">{error.message}</p>
            )}
          </VerdictRail>
          <StudioCard title="Test conditions" testId="durability-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Road class</dt><dd className="font-mono text-gray-100">{selectedRoad.label}</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Speed</dt><dd className="font-mono text-gray-100">{speed} km/h</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={{
        note: result ? undefined : "Not run yet. The numbers appear after a solve; the inputs below are live now.",
        rows,
        allInputs: (
          <div className="space-y-4" data-testid="durability-all-inputs">
            <ParamGroup title="Vehicle">
              <ParamInput id="dur-m-s" label="Sprung mass" unit="kg" step={10} value={params.m_s} onChange={(v) => setParams(p => ({ ...p, m_s: v }))} />
              <ParamInput id="dur-m-u" label="Unsprung mass" unit="kg" step={1} value={params.m_u} onChange={(v) => setParams(p => ({ ...p, m_u: v }))} />
              <ParamInput id="dur-k-s" label={DURABILITY_SPRING_RATE_LABEL} unit="N/m" step={500} value={params.k_s} onChange={(v) => setParams(p => ({ ...p, k_s: v }))} />
              <ParamInput id="dur-c" label="Damping" unit="Ns/m" step={50} value={params.c} onChange={(v) => setParams(p => ({ ...p, c: v }))} />
              <ParamInput id="dur-k-t" label="Tire stiffness" unit="N/m" step={10000} value={params.k_t} onChange={(v) => setParams(p => ({ ...p, k_t: v }))} />
              <ParamInput id="dur-mr" label="Motion ratio" unit="" step={0.05} value={params.MR} onChange={(v) => setParams(p => ({ ...p, MR: v }))} />
            </ParamGroup>
          </div>
        ),
      }}
      footer={{ build: "/simulate/durability", runAt: ranAt, acceptance: null }}
      inventory={DURABILITY_INVENTORY}
    >
      <div className="space-y-4">
        <StudioCard title="Road and speed" testId="durability-inputs">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {ROAD_CLASSES.map(rc => (
              <button
                key={rc.value}
                onClick={() => setRoadClass(rc.value)}
                className={`rounded-lg border p-2.5 text-left transition-colors ${
                  roadClass === rc.value
                    ? "border-[#C8F04B]/60 bg-[#C8F04B]/10"
                    : "border-[#222] hover:border-[#333]"
                }`}
              >
                <div className={`text-sm font-bold ${roadClass === rc.value ? "text-[#C8F04B]" : "text-zinc-200"}`}>{rc.value}</div>
                <div className="mt-0.5 text-xs leading-tight text-zinc-400">{rc.desc}</div>
              </button>
            ))}
          </div>
          <div className="mt-4 space-y-2">
            <div className="flex justify-between text-xs">
              <span className="text-gray-400">Vehicle speed</span>
              <span className="font-bold text-white">{speed} km/h</span>
            </div>
            <input
              type="range" min={10} max={200} step={5} value={speed}
              onChange={e => setSpeed(Number(e.target.value))}
              className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-[#222] accent-[#C8F04B]"
            />
            <div className="flex justify-between text-xs text-zinc-300">
              <span>10 km/h</span><span>200 km/h</span>
            </div>
          </div>
        </StudioCard>

        <StudioCard title="Results" bodyClassName="p-0">
          <div className="space-y-3 p-2">
            {!result && !loading && (
              <div className="flex h-40 items-center justify-center text-xs text-gray-400">
                Pick a road class and speed, then run the analysis.
              </div>
            )}
            <section
              id="panel-durability.panel.components"
              data-testid="durability-panel-components"
              className={panelClassName(visibility, "durability.panel.components")}
            >
              {result && (
                <div className="space-y-4 p-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-zinc-200">Relative durability index (higher = longer life)</h3>
                      <p className="text-xs text-zinc-400">Palmgren-Miner cumulative damage proxy (D = sum n_i/N_i) using schematic body-RMS scaling constants</p>
                    </div>
                    <span className="flex items-center gap-1.5 rounded border border-white/20 bg-white/5 px-2.5 py-1 font-mono text-xs text-gray-200">
                      <AlertTriangle size={12} aria-hidden />
                      SCHEMATIC / PLACEHOLDER CONSTANTS
                    </span>
                  </div>
                  {/* Wave 18 item 2: say what drives the ranking. */}
                  <p className="text-xs leading-relaxed text-gray-500" data-testid="durability-ranking-disclaimer">
                    Ranking only: generic S-N exponents (shock 3.5, spring 8, bushings 2.5, bearing 3.0) with body
                    acceleration as the load proxy. Not a predicted service life. Valid for comparing setups on the
                    same road class and speed.
                  </p>
                  <div className="space-y-3">
                    {result.components.map(comp => {
                      const barPct = Math.min(100, (comp.life_index / 200000) * 100);
                      const rawDamage = 100000 / Math.max(comp.life_index, 1000);
                      const damageFraction = Math.min(1.0, Math.max(0.01, rawDamage));
                      // D saturates at the 1.0 reference. Say so instead of printing a bare 1.000 for every worn part.
                      const damageSaturated = rawDamage >= 1.0;
                      const worn = isWorn(comp.condition);
                      return (
                        <div key={comp.name} className="space-y-1.5 rounded-xl border border-[#1c1c1f] bg-[#0e0e10] p-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-sm font-medium text-zinc-200">{comp.display_name}</span>
                            <div className="flex items-center gap-3">
                              <span className="font-mono text-xs text-zinc-300">
                                Schematic Proxy D (100k ref): <strong className="text-white">{damageSaturated ? ">= 1.0 (saturated, at or past reference)" : `${damageFraction.toFixed(3)}/1.0`}</strong>
                              </span>
                              <span className="text-sm font-bold text-white">{comp.life_index_label}</span>
                              <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${worn ? "border-red-500/40 bg-red-500/10 text-red-300" : "border-[#C8F04B]/40 bg-[#C8F04B]/10 text-[#C8F04B]"}`}>
                                {comp.condition}
                              </span>
                            </div>
                          </div>
                          <div className="h-1.5 overflow-hidden rounded-full bg-[#1a1a1a]">
                            <div
                              className={`h-full rounded-full transition-all duration-1000 ${worn ? "bg-red-500" : "bg-[#C8F04B]"}`}
                              style={{ width: `${barPct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </section>
            <section
              id="panel-durability.panel.score"
              data-testid="durability-panel-score"
              className={panelClassName(visibility, "durability.panel.score")}
            >
              {result && (
                <div className="flex flex-col items-center gap-2 p-4">
                  <ScoreGauge score={result.durability_score} />
                  <p className="text-xs text-zinc-400">Durability index (0-100, higher is better)</p>
                  <p className="max-w-[16rem] text-center text-xs leading-snug text-zinc-500">
                    Composite of body acceleration, suspension travel and tyre load variation, weighted
                    40/30/30. The weights and penalty coefficients are ours, not a published scale; the
                    component life beside it uses Palmgren-Miner.
                  </p>
                </div>
              )}
            </section>
          </div>
          <PanelChips
            panels={DURABILITY_PANELS}
            activeId={activePanel}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </StudioCard>
      </div>
    </StudioShell>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="flex h-full items-center justify-center text-sm text-gray-400">Loading environment&hellip;</div>}>
      <DurabilityDashboard />
    </Suspense>
  );
}
