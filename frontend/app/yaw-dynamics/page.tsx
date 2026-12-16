"use client";

import { useState, useCallback, useRef, useEffect, Suspense } from "react";
import { AlertTriangle } from "lucide-react";
import Plot from "../../components/sim/Plot";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import ParamInput, { ParamGroup } from "../../components/studio/analysis/ParamInput";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { YAW_INVENTORY, YAW_PANELS } from "../../components/studio/inventories-setup-analysis";
import { CockpitNumber, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useAuth } from "../../contexts/AuthContext";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { formatApiError } from "../../lib/api_client";
import {
  YAW_PROVENANCE_LABEL, applyYawEdit, seedYawFromVehicle, yawProvenance, yawRequestEstimated, yawRequestParams,
  yawStiffnessWarning,
  type YawPageParams, type YawSolverParams,
} from "../../lib/yawVehicle";
import { GRID, INK, LIME, MUTED, limeLayout } from "../../lib/chartTheme";
import {
  INCOMPARABLE_READING,
  LINEAR_GRADIENT_NOTE,
  YAW_MODEL_LIMIT,
  provenanceLine,
  readingIsComparable,
} from "../../lib/readingProvenance";

interface StabilityMetrics {
  understeer_gradient_deg_per_g: number;
  neutral_steer_speed_kmh: number | null;
  critical_speed_kmh?: number | null;
  characteristic_speed_kmh?: number | null;
  stability_index: number;
  yaw_natural_freq_hz: number;
  yaw_damping_ratio: number;
  handling_class: "understeer" | "neutral" | "oversteer";
  time_constant_s: number;
}

interface MMMResult {
  beta_deg: number[];
  delta_deg: number[];
  Fy_total_n: number[][];
  Mz_total_nm: number[][];
  understeer_gradient_deg_per_g: number;
  neutral_steer_speed_ms: number;
}

interface TransientResult {
  t: number[];
  beta_deg: number[];
  r_rads: number[];
  Fy_n: number[];
  Mz_nm: number[];
  settled_at_t: number;
  r_steady_state: number;
  delta_steer_deg: number;
  ay_required_g?: number;
  mu_limit_g?: number;
  infeasible?: boolean;
  feasibility_warning?: string;
}

const DEFAULT_VEHICLE: YawPageParams = {
  entered:        [],
  mass:           800.0,
  Iz:             1200.0,
  wheelbase:      2.70,
  cog_dist_front: 1.35,
  C_alpha_front:  120_000.0,
  C_alpha_rear:   140_000.0,
};

const fmt = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);

function YawDynamicsDashboard() {
  const { fetchWithAuth } = useAuth();
  const { vehicle } = useWorkspace();

  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo(DEFAULT_VEHICLE);
  const layers = useStudioLayers("yaw-dynamics");
  const [activePanel, setActivePanel] = useState(YAW_PANELS[0].id);

  // Drive from the shared Workspace vehicle (single source of truth); re-seed when
  // the active workspace vehicle changes so pages never run a split-brain car.
  const yawSeededFor = useRef<string | null>(null);
  useEffect(() => {
    if (vehicle && vehicle.id !== yawSeededFor.current) {
      yawSeededFor.current = vehicle.id;
      // Iz, CoG and Ca follow the vehicle's mass and wheelbase unless the user typed them.
      setParams((p) => seedYawFromVehicle(p, vehicle));
    }
  }, [vehicle, setParams]);

  const [simParams, setSimParams] = useState({
    v_ms:      27.78,
    radius_m:  100.0,
    t_total_s: 3.0,
  });

  const [metrics,   setMetrics]   = useState<StabilityMetrics | null>(null);
  const [mmmResult, setMmmResult] = useState<MMMResult | null>(null);
  const [transient, setTransient] = useState<TransientResult | null>(null);
  const [loading,   setLoading]   = useState(false);
  const [error,     setError]     = useState<string | null>(null);
  const [ranAt,     setRanAt]     = useState<string | null>(null);

  // The warning stays until the user types both stiffnesses: a value scaled from
  // the generic car is still not tire data.
  const frontProv = yawProvenance(params, "C_alpha_front");
  const rearProv = yawProvenance(params, "C_alpha_rear");
  const stiffnessWarning = yawStiffnessWarning(params);
  const edit = (patch: Partial<YawSolverParams>) => setParams((p) => applyYawEdit(p, patch));

  const sourceLabel = (axle: "front" | "rear") =>
    YAW_PROVENANCE_LABEL[axle === "front" ? frontProv : rearProv];

  const runAnalysis = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const solverParams = yawRequestParams(params);
      const estimated = yawRequestEstimated(params);
      const body = { params: solverParams, params_estimated: estimated, v_ms: simParams.v_ms, n_beta: 31, n_delta: 13 };

      const [yawRes, transRes] = await Promise.all([
        fetchWithAuth("/api/v1/intelligence/yaw", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
        fetchWithAuth("/api/v1/intelligence/yaw/transient", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ params: solverParams, params_estimated: estimated, v_ms: simParams.v_ms, radius_m: simParams.radius_m, t_total_s: simParams.t_total_s, dt_s: 0.005 }),
        }),
      ]);

      if (!yawRes.ok)   throw new Error(`Yaw API: ${yawRes.status}`);
      if (!transRes.ok) throw new Error(`Transient API: ${transRes.status}`);

      const yawData   = await yawRes.json();
      const transData = await transRes.json();

      setMetrics(yawData.stability_metrics);
      setMmmResult(yawData.mmm);
      setTransient(transData);
      setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
    } catch (e: any) {
      setError(formatApiError(e, "Yaw-dynamics request failed"));
    } finally {
      setLoading(false);
    }
  }, [params, simParams, fetchWithAuth]);

  // ── MMM chart data: middle steer angle in lime, the rest neutral ───────
  const mmmData = mmmResult
    ? mmmResult.delta_deg.map((delta, j) => ({
        type:  "scatter" as const,
        mode:  "lines" as const,
        name:  `δ=${delta.toFixed(1)}°`,
        x:     mmmResult.Fy_total_n.map(row => row[j]),
        y:     mmmResult.Mz_total_nm.map(row => row[j]),
        line:  {
          color: j === Math.floor(mmmResult.delta_deg.length / 2) ? LIME : "#8a8f98",
          width: j === Math.floor(mmmResult.delta_deg.length / 2) ? 2.5 : 1.25,
        },
      }))
    : [];

  // Stability lines (constant beta)
  const stabilityLines = mmmResult
    ? mmmResult.beta_deg
        .filter((_, i) => i % 4 === 0)
        .map((beta, i) => ({
          type:      "scatter" as const,
          mode:      "lines" as const,
          name:      `β=${beta.toFixed(0)}°`,
          x:         mmmResult.Fy_total_n[i * 4],
          y:         mmmResult.Mz_total_nm[i * 4],
          line:      { color: "#4a4f58", width: 1, dash: "dot" as const },
          showlegend: false,
        }))
    : [];

  // ── Transient chart data: sideslip lime, yaw rate neutral white ────────
  const transientData = transient
    ? [
        {
          type: "scatter" as const, mode: "lines" as const, name: "Sideslip β [deg]",
          x: transient.t, y: transient.beta_deg,
          line: { color: LIME, width: 2 }, yaxis: "y",
        },
        {
          type: "scatter" as const, mode: "lines" as const, name: "Yaw rate r [deg/s]",
          x: transient.t, y: transient.r_rads.map(r => r * 180 / Math.PI),
          line: { color: INK, width: 2 }, yaxis: "y2",
        },
      ]
    : [];

  const ayReqG = (simParams.v_ms ** 2) / (Math.max(Math.abs(simParams.radius_m), 0.1) * 9.81);
  const muLimitG = transient?.mu_limit_g ?? 1.35;
  const isInfeasible = Boolean(transient?.infeasible) || ayReqG > muLimitG;

  const finite = (v: number | null | undefined): v is number => typeof v === "number" && Number.isFinite(v);
  const vSpeed = metrics
    ? (metrics.handling_class === "oversteer" ? metrics.critical_speed_kmh : (metrics.characteristic_speed_kmh ?? metrics.neutral_steer_speed_kmh))
    : null;
  const vSpeedLabel = metrics?.handling_class === "oversteer" ? "Critical speed" : "Characteristic speed";

  const hasRun = Boolean(metrics && transient && !error);
  const numbers: CockpitNumber[] = hasRun && metrics ? [
    ...(finite(metrics.understeer_gradient_deg_per_g) ? [{ id: "yaw.number.understeer_gradient", label: "Understeer gradient", value: fmt(metrics.understeer_gradient_deg_per_g, 2), unit: "deg/g" }] : []),
    ...(finite(vSpeed) ? [{ id: "yaw.number.v_speed", label: vSpeedLabel, value: fmt(vSpeed, 0), unit: "km/h" }] : []),
    ...(finite(metrics.yaw_natural_freq_hz) ? [{ id: "yaw.number.yaw_freq", label: "Yaw natural frequency", value: fmt(metrics.yaw_natural_freq_hz, 2), unit: "Hz" }] : []),
    ...(finite(metrics.yaw_damping_ratio) ? [{ id: "yaw.number.yaw_damping", label: "Yaw damping ratio", value: fmt(metrics.yaw_damping_ratio, 3) }] : []),
  ] : [];

  const rows = hasRun && metrics && transient ? [
    { label: "Handling class", value: metrics.handling_class },
    ...(finite(metrics.stability_index) ? [{ label: "Stability index", value: fmt(metrics.stability_index, 4) }] : []),
    ...(finite(metrics.time_constant_s) ? [{ label: "Time constant", value: fmt(metrics.time_constant_s, 3), unit: "s" }] : []),
    ...(finite(transient.delta_steer_deg) ? [{ label: "Required steer", value: fmt(transient.delta_steer_deg, 2), unit: "deg" }] : []),
    ...(finite(transient.r_steady_state) ? [{ label: "Steady-state yaw rate", value: fmt(transient.r_steady_state * 180 / Math.PI, 2), unit: "deg/s" }] : []),
    ...(finite(transient.settled_at_t) ? [{ label: "Settled at t", value: fmt(transient.settled_at_t, 2), unit: "s" }] : []),
    { label: "Lateral accel required", value: fmt(ayReqG, 2), unit: "g" },
    ...(finite(transient.mu_limit_g) ? [{ label: "Tire grip limit", value: fmt(transient.mu_limit_g as number, 2), unit: "g" }] : []),
    { label: "Speed", value: fmt(simParams.v_ms * 3.6, 0), unit: "km/h" },
    { label: "Corner radius", value: fmt(simParams.radius_m, 0), unit: "m" },
    { label: "Mass", value: fmt(params.mass, 0), unit: "kg" },
    { label: "Wheelbase", value: fmt(params.wheelbase, 2), unit: "m" },
  ] : [];

  const visibility = panelVisibility(layers.mode, YAW_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const plotCfg = { responsive: true, displayModeBar: false };

  return (
    <StudioShell
      pageId="yaw-dynamics"
      title="Yaw dynamics"
      subtitle="Milliken Moment Method diagram and 2-DOF transient bicycle model"
      methodLabel="MMM + 2-DOF bicycle"
      status={{ label: loading ? "Working" : error ? "Failed" : hasRun ? "Computed" : "Not run", tone: loading ? "idle" : error ? "bad" : hasRun ? "ok" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Compute MMM", onClick: runAnalysis, loading }}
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
            status={loading ? "RUNNING" : error ? "FAILED" : hasRun ? "OK" : "NOT_RUN"}
            statusLabel={loading ? "Working" : error ? "Failed" : hasRun ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="/intelligence/yaw + transient"
          >
            <p data-testid="yaw-scope-note" className="text-xs leading-relaxed text-gray-400">
              Linear 2-DOF bicycle model with constant cornering stiffness. It saturates at the tire
              grip limit: a feasible result here is not a lap-time statement.
            </p>
            {isInfeasible && hasRun && (
              <div
                data-testid="yaw-infeasible-warning"
                role="alert"
                className="mt-3 rounded border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs leading-snug text-red-300"
              >
                <strong>INFEASIBLE, EXCEEDS TIRE GRIP:</strong>{" "}
                {transient?.feasibility_warning ||
                  `${fmt(ayReqG, 2)} g required lateral acceleration (v=${fmt(simParams.v_ms * 3.6, 0)} km/h, R=${fmt(simParams.radius_m, 0)} m) exceeds ${fmt(muLimitG, 2)} g tire grip limit; the linear bicycle model saturates.`}
              </div>
            )}
            {error && (
              <p className="mt-3 text-xs leading-snug text-red-300">{error}</p>
            )}
          </VerdictRail>
          <StudioCard title="Where these numbers come from" testId="yaw-reading-provenance">
            {(() => {
              const named = vehicle as unknown as { name?: string } | null;
              const prov = {
                car: named?.name ?? `generic page car, ${params.mass.toFixed(0)} kg`,
                tyres: `fitted cornering stiffness ${params.C_alpha_front.toFixed(0)} / ${params.C_alpha_rear.toFixed(0)} N/rad, not a measured tyre`,
                aero: "none: the yaw model carries no aero terms",
              };
              return (
                <>
                  <p data-testid="yaw-provenance-line" className="text-xs leading-relaxed text-gray-300">
                    {provenanceLine(prov)}
                  </p>
                  {!readingIsComparable(prov) && (
                    <p className="mt-2 text-xs leading-snug text-amber-300">{INCOMPARABLE_READING}</p>
                  )}
                  <p data-testid="yaw-model-limit" className="mt-3 text-xs leading-relaxed text-gray-400">
                    {YAW_MODEL_LIMIT}
                  </p>
                  <p data-testid="yaw-definition-note" className="mt-2 text-xs leading-relaxed text-gray-400">
                    {LINEAR_GRADIENT_NOTE}
                  </p>
                </>
              );
            })()}
          </StudioCard>
          <StudioCard title="Test conditions" testId="yaw-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Analysis speed</dt><dd className="font-mono text-gray-100">{fmt(simParams.v_ms * 3.6, 1)} km/h</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Corner radius</dt><dd className="font-mono text-gray-100">{fmt(simParams.radius_m, 0)} m</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Transient time</dt><dd className="font-mono text-gray-100">{fmt(simParams.t_total_s, 1)} s</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">MMM grid</dt><dd className="font-mono text-gray-100">31 beta x 13 delta</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={{
        note: hasRun ? undefined : "Not run yet. The numbers appear after a solve; the inputs below are live now.",
        rows,
        allInputs: (
          <div className="space-y-4" data-testid="yaw-all-inputs">
            <ParamGroup title="Vehicle">
              <ParamInput id="yaw-mass" label="Mass" unit="kg" step={10} value={params.mass} onChange={(v) => edit({ mass: v })} />
              <ParamInput id="yaw-iz" label="Yaw inertia Iz" unit="kg m2" step={50} value={params.Iz} onChange={(v) => edit({ Iz: v })} />
              <ParamInput id="yaw-wheelbase" label="Wheelbase" unit="m" step={0.05} value={params.wheelbase} onChange={(v) => edit({ wheelbase: v })} />
              <ParamInput id="yaw-cog" label="CoG to front" unit="m" step={0.05} value={params.cog_dist_front} onChange={(v) => edit({ cog_dist_front: v })} />
              <ParamInput id="yaw-caf" label="Ca front (axle)" unit="kN/rad" step={5} value={params.C_alpha_front / 1000} onChange={(v) => edit({ C_alpha_front: v * 1000 })} />
              <div className="text-right font-mono text-xs text-gray-500 -mt-2" data-testid="c-alpha-front-source">
                {sourceLabel("front")}
              </div>
              <ParamInput id="yaw-car" label="Ca rear (axle)" unit="kN/rad" step={5} value={params.C_alpha_rear / 1000} onChange={(v) => edit({ C_alpha_rear: v * 1000 })} />
              <div className="text-right font-mono text-xs text-gray-500 -mt-2" data-testid="c-alpha-rear-source">
                {sourceLabel("rear")}
              </div>
              {/* Wave 13 item 1: flagged while either value is still the generic default. */}
              {stiffnessWarning && (
                <div
                  className="flex items-start gap-1.5 rounded border border-white/20 bg-white/5 px-2 py-1.5 text-xs leading-snug text-gray-200"
                  data-testid="generic-c-alpha-warning"
                >
                  <AlertTriangle size={13} className="mt-0.5 shrink-0" aria-hidden />
                  <span>{stiffnessWarning.text}</span>
                </div>
              )}
            </ParamGroup>
            <ParamGroup title="Simulation">
              <ParamInput id="yaw-speed" label="Analysis speed" unit="km/h" step={5} value={Number((simParams.v_ms * 3.6).toFixed(1))} onChange={(v) => setSimParams((p) => ({ ...p, v_ms: v / 3.6 }))} />
              <ParamInput id="yaw-radius" label="Corner radius" unit="m" step={5} value={simParams.radius_m} onChange={(v) => setSimParams((p) => ({ ...p, radius_m: v }))} />
              <ParamInput id="yaw-ttotal" label="Transient time" unit="s" step={0.5} value={simParams.t_total_s} onChange={(v) => setSimParams((p) => ({ ...p, t_total_s: v }))} />
            </ParamGroup>
          </div>
        ),
      }}
      footer={{ build: "/intelligence/yaw + transient", runAt: ranAt, acceptance: null }}
      inventory={YAW_INVENTORY}
    >
      <StudioCard title="Results" bodyClassName="p-0">
        <div className="space-y-3 p-2">
          <section
            id="panel-yaw.panel.mmm"
            data-testid="yaw-panel-mmm"
            className={panelClassName(visibility, "yaw.panel.mmm")}
          >
            {mmmResult ? (
              <>
                <Plot
                  data={[...mmmData, ...stabilityLines]}
                  layout={limeLayout(
                    `Milliken Moment Method diagram, ${fmt(simParams.v_ms, 0)} m/s (${fmt(simParams.v_ms * 3.6, 0)} km/h)`,
                    "Total lateral force Fy (N)",
                    "Total yaw moment Mz (N m)",
                    {
                      shapes: [
                        { type: "line", x0: -1, x1: 1, y0: 0, y1: 0, xref: "paper", yref: "y",
                          line: { color: "#333", width: 1, dash: "dash" } },
                      ],
                    },
                  )}
                  useResizeHandler style={{ width: "100%", height: 380 }} config={plotCfg}
                />
                {/* Wave 13 item 1: the diagram itself says what drives it. */}
                {stiffnessWarning && (
                  <div
                    className="mt-2 flex items-start gap-1.5 text-xs leading-snug text-gray-300"
                    data-testid="generic-c-alpha-diagram-note"
                  >
                    <AlertTriangle size={13} className="mt-0.5 shrink-0" aria-hidden />
                    <span>{stiffnessWarning.text}</span>
                  </div>
                )}
              </>
            ) : (
              <div className="flex h-80 items-center justify-center text-xs text-gray-400">
                Run Compute MMM to solve the diagram
              </div>
            )}
          </section>
          <section
            id="panel-yaw.panel.transient"
            data-testid="yaw-panel-transient"
            className={panelClassName(visibility, "yaw.panel.transient")}
          >
            {transient ? (
              <Plot
                data={transientData}
                layout={limeLayout(
                  `Transient yaw response, R=${fmt(simParams.radius_m, 0)} m at ${fmt(simParams.v_ms * 3.6, 0)} km/h`,
                  "Time (s)",
                  "Sideslip beta (deg)",
                  {
                    yaxis2: {
                      title: { text: "Yaw rate (deg/s)", font: { size: 11, color: MUTED } },
                      overlaying: "y",
                      side: "right",
                      color: MUTED,
                      gridcolor: GRID,
                    },
                    shapes: [
                      {
                        type: "line",
                        x0: transient.settled_at_t, x1: transient.settled_at_t,
                        y0: 0, y1: 1, yref: "paper", xref: "x",
                        line: { color: LIME, width: 1, dash: "dot" },
                      },
                    ],
                    annotations: transient.settled_at_t < simParams.t_total_s * 0.95 ? [
                      {
                        x: transient.settled_at_t, y: 0.95, yref: "paper",
                        text: `Settled t=${fmt(transient.settled_at_t, 2)} s`,
                        font: { color: LIME, size: 9 },
                        showarrow: false,
                        xanchor: "left",
                      },
                    ] : [],
                  },
                )}
                useResizeHandler style={{ width: "100%", height: 300 }} config={plotCfg}
              />
            ) : (
              <div className="flex h-60 items-center justify-center text-xs text-gray-400">
                Run Compute MMM to see the transient response
              </div>
            )}
          </section>
        </div>
        <PanelChips
          panels={YAW_PANELS}
          activeId={activePanel}
          pinned={layers.pinned}
          onShow={showPanel}
          onPin={layers.pin}
          variant="in-card"
        />
      </StudioCard>
    </StudioShell>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="flex h-full items-center justify-center text-sm text-gray-400">Loading environment&hellip;</div>}>
      <YawDynamicsDashboard />
    </Suspense>
  );
}
