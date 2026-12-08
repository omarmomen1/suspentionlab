
"use client";
import { useState, Suspense } from "react";
import { alertModal } from "../../components/sim/ModalHost";
import { useJobPolling } from "../../hooks/useJobPolling";

import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useAuth } from "../../contexts/AuthContext";
import { apiFetch } from "../../lib/api";

import Plot from "../../components/sim/Plot";
import SessionEndedNotice from "../../components/sim/SessionEndedNotice";
import { problemFromResponse, problemFromThrown, networkProblem, isNetworkFailure, asProblem, isSessionProblem, isAccessProblem } from "../../lib/apiProblem";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import { sweepVehicleNote } from "../../lib/sweepAssumption";
import { detectGridEdgeOptimum } from "../../lib/gridEdgeOptimum";
import { SWEEP_MAX_GRID_RES } from "../../lib/sweepLimits";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import { FormField, fieldClass } from "../../components/studio/analysis/FormField";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { SENSITIVITY_INVENTORY, SENSITIVITY_PANELS } from "../../components/studio/inventories-setup-analysis";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { GRID, INK, LIME, limeLayout } from "../../lib/chartTheme";

const nf = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);
const LIME_SCALE: [number, string][] = [[0, "#10140a"], [1, LIME]];
const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Units for the axis names, so the edge warning can name the bound it sits on. */
const VAR_UNITS: Record<string, string> = {
  "Spring Rate (ks)": "N/m",
  "Damping (c)": "Ns/m",
  "Tire Stiffness (kt)": "N/m",
};
const axisLabel = (raw: string) => (VAR_UNITS[raw] ? `${raw} [${VAR_UNITS[raw]}]` : raw);

interface SensitivityResults {
  error?: boolean;
  message?: string;
  Z?: number[][];
  X?: number[] | number[][];
  Y?: number[] | number[][];
  min_x?: number;
  min_y?: number;
  min_z?: number;
  /** Sprung ride frequency at the winning cell, computed by the route. Absent on a backend deployed before this field existed. */
  min_f_n_hz?: number;
}

function SensitivitySweepDashboard() {
  const { authHeader } = useAuth();
  const { pollJob } = useJobPolling();

  const [isRunning, setIsRunning] = useState(false);
  const [ranAt, setRanAt] = useState<string | null>(null);
  const layers = useStudioLayers("sensitivity");
  const [activePanel, setActivePanel] = useState(SENSITIVITY_PANELS[0].id);
  const [results, setResults] = useState<SensitivityResults | null>(null);

  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo({
    var_x: "Spring Rate (ks)",
    var_y: "Damping (c)",
    objective: "Balanced (Comfort + Grip)",
    grid_res: 20
  });

  const runSimulation = async () => {
    if (params.var_x === params.var_y) { void alertModal("Please select different variables for X and Y axes."); return; }
    setIsRunning(true);
    setResults(null);
    setRanAt(null);
    try {
      const res = await apiFetch("/api/v1/simulate/sweep", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params)
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        setResults({ error: true, ...problemFromResponse(res, body, "Sweep failed") });
        setIsRunning(false);
        return;
      }
      const data = await res.json();
      
      if (data.status === "COMPLETED" && data.result) {
        setResults(data.result);
        setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
        setIsRunning(false);
        return;
      }

      if (data.job_id) {
        pollJob({
          jobId: data.job_id,
          authHeader,
          onCompleted: (result) => {
            setResults(result);
            setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
            setIsRunning(false);
          },
          onFailed: (msg) => {
            setResults({ error: true, message: msg });
            setIsRunning(false);
          },
        });
      } else {
        setResults(data);
        setIsRunning(false);
      }
    } catch (err) {
      console.error(err);
      setResults({ error: true, ...(isNetworkFailure(err) ? networkProblem("The sweep request did not come back from the server, so there is no result. Check your connection and retry.") : { message: "The sweep request failed. Check your connection and try again." }) });
      setIsRunning(false);
    }
  };

  const hasResults = Boolean(results && !results.error);
  const r = results as SensitivityResults | null;
  const solved = Boolean(hasResults && r && Array.isArray(r.X) && Array.isArray(r.Y) && Array.isArray(r.Z));
  const finite = (v: number | undefined): v is number => typeof v === "number" && Number.isFinite(v);

  const numbers: CockpitNumber[] = solved && r ? [
    ...(finite(r.min_x) ? [{ id: "sensitivity.number.best_x", label: `Best ${params.var_x}`, value: nf(r.min_x, 0) }] : []),
    ...(finite(r.min_y) ? [{ id: "sensitivity.number.best_y", label: `Best ${params.var_y}`, value: nf(r.min_y, 0) }] : []),
    ...(finite(r.min_f_n_hz) ? [{ id: "sensitivity.number.ride_freq", label: "Ride frequency at best point", value: nf(r.min_f_n_hz, 2), unit: "Hz" }] : []),
    ...(finite(r.min_z) ? [{ id: "sensitivity.number.score", label: "Objective score at minimum", value: nf(r.min_z, 4) }] : []),
    { id: "sensitivity.number.points", label: "Grid points solved", value: String((r.X?.length ?? 0) * (Array.isArray(r.X?.[0]) ? (r.X[0] as number[]).length : (r.Y?.length ?? 0))) },
  ] : [];

  const visibility = panelVisibility(layers.mode, SENSITIVITY_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const rangeOf = (v: number[] | number[][] | undefined) => {
    if (!v || !v.length) return null;
    const flat = (v as Array<number | number[]>).flat().filter((n): n is number => Number.isFinite(n));
    return flat.length ? `${nf(Math.min(...flat), 0)} to ${nf(Math.max(...flat), 0)}` : null;
  };
  const rows = solved && r ? [
    { label: "X axis", value: params.var_x },
    { label: "Y axis", value: params.var_y },
    { label: "Objective", value: params.objective },
    { label: "Grid", value: `${r.X?.length} x ${r.Y?.length}` },
    ...(rangeOf(r.X) ? [{ label: "X range", value: rangeOf(r.X) as string }] : []),
    ...(rangeOf(r.Y) ? [{ label: "Y range", value: rangeOf(r.Y) as string }] : []),
  ] : [];

  const axisSelect = (id: string, label: string, value: string, key: "var_x" | "var_y") => (
    <FormField label={label}>
      <select id={id} aria-label={label} value={value} onChange={(e) => setParams({ ...params, [key]: e.target.value })} className={fieldClass}>
        <option>Spring Rate (ks)</option>
        <option>Damping (c)</option>
        <option>Tire Stiffness (kt)</option>
      </select>
    </FormField>
  );

  const plotCfg = { displayModeBar: false, responsive: true };
  // The sweep reports the lowest cell it solved. When that cell is on the edge
  // of the grid, the number is a bound rather than a valley, and the user has
  // to be told which bound so they can widen the range and re-run.
  const edge = solved && r
    ? detectGridEdgeOptimum({
        x: r.X,
        y: r.Y,
        minX: r.min_x,
        minY: r.min_y,
        xLabel: axisLabel(params.var_x),
        yLabel: axisLabel(params.var_y),
      })
    : null;
  const verdictBody = results?.error && (isSessionProblem(asProblem(results)) || isAccessProblem(asProblem(results))) ? (
    <SessionEndedNotice problem={results} />
  ) : results?.error ? (
    <p role="alert" className="break-words text-xs text-fault">{results.message as string}</p>
  ) : solved ? (
    <>
      {edge?.onEdge ? (
        <p
          role="status"
          data-testid="sensitivity-edge-warning"
          className="mb-1 break-words border-l-2 border-warning pl-2 text-xs leading-relaxed text-gray-100"
        >
          {edge.message}
        </p>
      ) : null}
      <p className="text-xs leading-relaxed text-gray-300">Minimum valley coordinate found on the objective surface. It is the lowest point on the grid you solved, not a proven global optimum.</p>
    </>
  ) : (
    <p className="text-xs leading-relaxed text-gray-400">Not run. Pick two different variables and an objective, then generate the surface.</p>
  );

  return (
    <StudioShell
      pageId="sensitivity"
      title="Sensitivity Sweep"
      subtitle="Parameter grid optimization"
      methodLabel="Quarter-car sweep"
      status={{ label: isRunning ? "Running" : results?.error ? "Failed" : solved ? "Computed" : "Not run", tone: isRunning ? "idle" : results?.error ? "bad" : solved ? "ok" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Generate Surface", onClick: runSimulation, loading: isRunning }}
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
            status={isRunning ? "RUNNING" : results?.error ? "FAILED" : solved ? "OK" : "NOT_RUN"}
            statusLabel={isRunning ? "Running" : results?.error ? "Failed" : solved ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="/simulate/sweep"
          >
            <div data-testid="sensitivity-verdict" className="break-words">{verdictBody}</div>
          </VerdictRail>
          <StudioCard title="Test conditions" testId="sensitivity-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Grid density</dt><dd className="font-mono text-gray-100">{params.grid_res} x {params.grid_res}</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Points to solve</dt><dd className="font-mono text-gray-100">{params.grid_res * params.grid_res}</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={solved ? { rows } : undefined}
      footer={{ build: "/simulate/sweep", runAt: ranAt, acceptance: null }}
      inventory={SENSITIVITY_INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <StudioCard title="Grid setup" testId="sensitivity-inputs">
          <div className="grid gap-3 md:grid-cols-2">
            {axisSelect("sensitivity-var-x", "X-Axis Variable", params.var_x, "var_x")}
            {axisSelect("sensitivity-var-y", "Y-Axis Variable", params.var_y, "var_y")}
            <FormField label="Z-Axis Objective">
              <select id="sensitivity-objective" aria-label="Z-Axis Objective" value={params.objective} onChange={(e) => setParams({ ...params, objective: e.target.value })} className={fieldClass}>
                <option>Balanced (Comfort + Grip)</option>
                <option>Ride Comfort (ISO RMS)</option>
                <option>Grip (Tire RMS)</option>
              </select>
            </FormField>
            <p className="md:col-span-2 text-xs leading-relaxed text-gray-400" data-testid="sensitivity-vehicle-note">
              {sweepVehicleNote()}
            </p>
            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-gray-400">Grid Density</span>
                <span className="font-mono text-xs text-signal">{params.grid_res}x{params.grid_res}</span>
              </div>
              <input aria-label="Grid density" type="range" min="10" max={SWEEP_MAX_GRID_RES} step="1" value={params.grid_res} onChange={(e) => setParams({ ...params, grid_res: Number(e.target.value) })} className="w-full accent-signal" />
              <p className="mt-1 text-xs text-gray-500">Higher resolution increases solve time as {params.grid_res * params.grid_res} ODE simulations are executed. The sweep route accepts up to {SWEEP_MAX_GRID_RES} per axis.</p>
            </div>
          </div>
        </StudioCard>

        {isRunning ? (
          <StudioCard title="Running" testId="sensitivity-running">
            <p className="text-xs text-gray-400">Computing {params.grid_res * params.grid_res} points.</p>
          </StudioCard>
        ) : null}

        {solved && r ? (
          <StudioCard title="Results" bodyClassName="p-0" testId="sensitivity-results">
            <div className="space-y-3 p-2" id="sim-report">
              <section id="panel-sensitivity.panel.surface" data-testid="sensitivity-panel-surface" className={panelClassName(visibility, "sensitivity.panel.surface")}>
                <Plot
                  data={[
                    { z: r.Z, x: r.X, y: r.Y, type: "surface" as never, colorscale: LIME_SCALE, showscale: false },
                    ...(finite(r.min_x) && finite(r.min_y) && finite(r.min_z) ? [{ x: [r.min_x], y: [r.min_y], z: [r.min_z], mode: "markers+text" as never, type: "scatter3d" as never, marker: { size: 6, color: INK, symbol: "diamond" }, text: ["Minimum"], textposition: "top center", textfont: { color: INK, size: 10 } }] : []),
                  ] as never}
                  layout={limeLayout("Design space topography (3D)", "", "", {
                    margin: { l: 0, r: 0, t: 40, b: 0 },
                    scene: {
                      xaxis: { title: { text: params.var_x }, gridcolor: GRID, showbackground: false },
                      yaxis: { title: { text: params.var_y }, gridcolor: GRID, showbackground: false },
                      zaxis: { title: { text: params.objective }, gridcolor: GRID, showbackground: false },
                      camera: { eye: { x: 1.5, y: 1.5, z: 1.2 } },
                    },
                  })}
                  useResizeHandler style={{ width: "100%", height: 400 }} config={plotCfg}
                />
              </section>
              <section id="panel-sensitivity.panel.contour" data-testid="sensitivity-panel-contour" className={panelClassName(visibility, "sensitivity.panel.contour")}>
                <Plot
                  data={[
                    { z: r.Z, x: r.X, y: r.Y, type: "contour" as never, colorscale: LIME_SCALE, colorbar: { title: { text: params.objective } } },
                    ...(finite(r.min_x) && finite(r.min_y) ? [{ x: [r.min_x], y: [r.min_y], type: "scatter" as never, mode: "markers" as never, name: "Minimum", marker: { size: 9, color: INK, symbol: "diamond" } }] : []),
                  ] as never}
                  layout={limeLayout("Design space contour", params.var_x, params.var_y)}
                  useResizeHandler style={{ width: "100%", height: 400 }} config={plotCfg}
                />
              </section>
            </div>
            <PanelChips panels={SENSITIVITY_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
          </StudioCard>
        ) : null}
      </div>
    </StudioShell>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="flex h-full items-center justify-center text-sm text-gray-400">Loading environment&hellip;</div>}>
      <SensitivitySweepDashboard />
    </Suspense>
  );
}
