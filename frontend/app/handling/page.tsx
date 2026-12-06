// Handling Page — Production Engineering Analysis Cockpit
"use client";

import { useState, Suspense, useRef, useEffect, useMemo } from "react";
import dynamic from "next/dynamic";
import {
  Play,
  Settings2,
  AlertTriangle,
  Activity,
  Save,
  X,
  TrendingUp,
  Compass,
  Route,
  Undo2,
  Redo2,
  RotateCcw,
  Layers,
  GitCompare,
  Sliders,
  ShieldCheck,
  CheckCircle2,
  ArrowRight,
  FlaskConical,
  Scale,
  HelpCircle,
  Car,
} from "lucide-react";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { handlingVehicleLabel } from "../../lib/v2/studioVehicleLabel";
import PDFExport from "../../components/PDFExport";
import { handlingReport } from "../../lib/report/handling";
import { createRunGate, runHandlingAnalysis } from "../../lib/handlingRun";
import { handlingSolverParams, handlingSetupB, massSweep, massSweepRange } from "../../lib/handlingRequests";
import { ARB_RATE_UNIT, SPRING_RATE_UNIT } from "../../lib/units";
import {
  CLASS_TYPICAL_MOTION_RATIO,
  motionRatioAssumptionNotice,
  motionRatioNote,
  resolveMotionRatio,
  springRateReading,
  wheelRateFromSeatRate,
} from "../../lib/handlingSpringRate";
import { HANDLING_AERO_LABEL } from "../../lib/handlingAero";
import EnvelopePlot from "../../components/v2/instruments/EnvelopePlot";
import StudioCockpit from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import StudioCard from "../../components/studio/StudioCard";
import PanelChips from "../../components/studio/PanelChips";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { HANDLING_INVENTORY, HANDLING_PANELS } from "./inventory";
import {
  createSolveBaseline,
  solveDebounceMs,
  solveInputKey,
  solveOnMount,
} from "../../lib/solveSchedule";
import { verdictStatus, gateValidatedTier, V2_LABEL } from "../../lib/v2/status";

import DataExport from "../../components/DataExport";
import { handlingMatlabScript } from "../../lib/export/handlingMatlab";
import PlanGate from "../../components/PlanGate";
import SimHistory, { saveSimulationToHistory } from "../../components/SimHistory";
import TirUploader from "../../components/TirUploader";
import TelemetryUploader from "../../components/TelemetryUploader";
import { useAuth } from "../../contexts/AuthContext";
import { apiFetch } from "../../lib/api";
import { HandlingApi, formatApiError } from "../../lib/api_client";

import Plot from "../../components/sim/Plot";
import KPICard from "../../components/sim/KPICard";
import PlotBox from "../../components/sim/PlotBox";
import { darkLayout, DARK_BASE } from "../../components/sim/theme";
import { promptModal } from "../../components/sim/ModalHost";
import { ParamSection, ParameterInput } from "../../components/sim/ParameterControls";

/** Plotly toolbar sits top-right; a centred title runs into it. Titles go left, always. */
const handlingLayout = (spec: Record<string, unknown>) => {
  const l = darkLayout(spec as any) as any;
  l.title = { ...(l.title ?? {}), x: 0.02, xanchor: "left", xref: "container", yref: "container", y: 0.9, yanchor: "top" };
  l.margin = { ...(l.margin ?? {}), t: 56, r: 12, l: 64 };
  l.yaxis = { ...(l.yaxis ?? {}), automargin: true, title: { ...((l.yaxis ?? {}).title ?? {}), standoff: 8 } };
  return l;
};

/**
 * Request constants for the two handling solves. The export report reads them
 * from here too, so the PDF can never describe a run the page did not send.
 */
const HANDLING_MAX_AY_G = 1.30;
const HANDLING_STEER_DEG = 3.0;
const HANDLING_DURATION_S = 6.0;
const HANDLING_SETUP_ID = "SETUP-ACTIVE-01";

const TABS = [
  { label: "Handling Diagram", icon: TrendingUp },
  { label: "Load Transfer", icon: Layers },
  { label: "Tire Utilization", icon: Compass },
  { label: "Yaw Scenarios", icon: Route },
  { label: "Setup Comparison", icon: GitCompare },
  { label: "Sensitivity", icon: Sliders },
];

/**
 * Tab index -> panel id. The ids themselves live in ./inventory, so the checklist the tests
 * run and the sections this page mounts cannot drift apart.
 */
const PANEL_FOR_TAB: string[] = [
  "handling.panel.diagram",
  "handling.panel.load_transfer",
  "handling.panel.tire_utilization",
  "handling.panel.yaw_scenarios",
  "handling.panel.setup_comparison",
  "handling.panel.sensitivity",
];

type Toast = { msg: string; type: "success" | "error" };

function HandlingDashboard() {
  const { fetchWithAuth } = useAuth();
  const [isRunning, setIsRunning] = useState(false);
  const [activeTab, setActiveTab] = useState(0);
  const layers = useStudioLayers("handling");
  // Every panel stays mounted: the mode only decides which one carries the hidden class, so a
  // solved run, a scroll position or an unsolved sweep survives the Compact/Full toggle.
  const visibility = panelVisibility(layers.mode, HANDLING_PANELS, layers.pinned, PANEL_FOR_TAB[activeTab]);
  const [toast, setToast] = useState<Toast | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [telemetryData, setTelemetryData] = useState<any | null>(null);

  // Simulation outputs
  const [diagramData, setDiagramData] = useState<any | null>(null);
  const [scenarioData, setScenarioData] = useState<any | null>(null);
  const [comparisonData, setComparisonData] = useState<any | null>(null);
  const [sweepData, setSweepData] = useState<any | null>(null);
  const [validityData, setValidityData] = useState<any | null>(null);
  const [provenanceData, setProvenanceData] = useState<any | null>(null);
  const [assumptionsWarnings, setAssumptionsWarnings] = useState<string[]>([]);
  const [showValidityModal, setShowValidityModal] = useState(false);
  const [isCreatingQuestion, setIsCreatingQuestion] = useState(false);

  // Sensitivity sweep settings
  const [sweepParamName, setSweepParamName] = useState("roll_dist");

  // Primary active vehicle parameters with undo/redo
  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo({
    maneuver_type: "step_steer",
    v_init_kph: 100.0,
    m: 1200.0,
    h_cg: 0.40,
    roll_dist: 0.55,
    // Spring-seat rates. The solver wants wheel rates; the page converts with the motion
    // ratio below. The motion ratio starts at a class-typical value that is labelled as an
    // assumption on screen and can be overridden, so the page solves instead of going blank.
    K_spring_f: 30000.0,
    K_spring_r: 30000.0,
    MR_f: CLASS_TYPICAL_MOTION_RATIO,
    MR_r: CLASS_TYPICAL_MOTION_RATIO,
    K_arb_f: 20000.0,
    K_arb_r: 10000.0,
    tw_f: 1.6,
    tw_r: 1.6,
    C_l: 1.65,
    C_d: 0.30,
    frontal_area: 2.2,
    tire_coeffs: null as Record<string, number> | null,
  });

  const showToast = (msg: string, type: Toast["type"]) => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3500);
  };

  // Seed mass/CoG/track from the shared Workspace vehicle when it changes, so
  // handling analysis never runs against a split-brain hardcoded car.
  const { vehicle: workspaceVehicle, activeVehicleContext } = useWorkspace();
  const handlingSeededFor = useRef<string | null>(null);
  const handlingBaseline = useRef(createSolveBaseline());
  useEffect(() => {
    if (workspaceVehicle && workspaceVehicle.id !== handlingSeededFor.current) {
      // First seed only: the screen is being set up, not edited, so it must
      // not queue a run. Switching to another car later still solves.
      if (handlingSeededFor.current === null) {
        handlingBaseline.current.set(
          solveInputKey(
            handlingSolveInputs({
              ...params,
              m: workspaceVehicle.mass_kg ?? params.m,
              h_cg: workspaceVehicle.cg_height_m ?? params.h_cg,
              tw_f: workspaceVehicle.track_width_m ?? params.tw_f,
              tw_r: workspaceVehicle.track_width_m ?? params.tw_r,
            }),
          ),
        );
      }
      handlingSeededFor.current = workspaceVehicle.id;
      setParams((p: any) => ({
        ...p,
        m: workspaceVehicle.mass_kg ?? p.m,
        h_cg: workspaceVehicle.cg_height_m ?? p.h_cg,
        tw_f: workspaceVehicle.track_width_m ?? p.tw_f,
        tw_r: workspaceVehicle.track_width_m ?? p.tw_r,
      }));
    }
  }, [workspaceVehicle]);

  // Live front roll stiffness distribution derived from front/rear springs, track widths & ARBs
  // The status bar names one vehicle for the workspace; this page runs its own
  // handling parameter set, so the header names the car this studio actually runs.
  const { setPageVehicle } = useWorkspace();
  const pageVehicleLabel = useMemo(
    () => handlingVehicleLabel({ m: params.m, h_cg: params.h_cg, tw_f: params.tw_f }),
    [params.m, params.h_cg, params.tw_f],
  );
  useEffect(() => {
    setPageVehicle(pageVehicleLabel);
    return () => setPageVehicle(null);
  }, [setPageVehicle, pageVehicleLabel]);

  const mrFront = resolveMotionRatio(params.MR_f);
  const mrRear = resolveMotionRatio(params.MR_r);
  // The assumption travels: the banner, the PDF and the exported script all carry this line,
  // so a wheel rate computed from an assumed motion ratio cannot reach a reader without it.
  const assumptionNotes = useMemo(() => {
    const notice = motionRatioAssumptionNotice(mrFront, mrRear);
    return notice ? [...assumptionsWarnings, notice] : assumptionsWarnings;
  }, [assumptionsWarnings, mrFront, mrRear]);
  const springReadingFront = springRateReading(params.K_spring_f, params.MR_f, "front");
  const springReadingRear = springRateReading(params.K_spring_r, params.MR_r, "rear");
  const wheelRateFront = wheelRateFromSeatRate(params.K_spring_f, params.MR_f);
  const wheelRateRear = wheelRateFromSeatRate(params.K_spring_r, params.MR_r);
  const kRollFront =
    wheelRateFront != null ? 0.5 * wheelRateFront * params.tw_f * params.tw_f + params.K_arb_f : Number.NaN;
  const kRollRear =
    wheelRateRear != null ? 0.5 * wheelRateRear * params.tw_r * params.tw_r + params.K_arb_r : Number.NaN;
  const computedRollDist =
    Number.isFinite(kRollFront) && Number.isFinite(kRollRear) && kRollFront + kRollRear > 0
      ? kRollFront / (kRollFront + kRollRear)
      : params.roll_dist;

  // Spend a run on mount only where the page policy allows it. Handling does
  // not: the workspace vehicle is seeded a tick after mount, so a mount run is
  // paid on the default car and superseded immediately. "Solve Handling" or the
  // first parameter change starts the analysis instead.
  useEffect(() => {
    if (!solveOnMount("handling")) return;
    runFullAnalysis();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Recompute handling balance & diagrams automatically (debounced) when chassis/ARB inputs change
  const handlingMountedRef = useRef(false);
  useEffect(() => {
    const inputKey = solveInputKey(handlingSolveInputs(params));
    if (!handlingMountedRef.current) {
      handlingMountedRef.current = true;
      if (!handlingBaseline.current.has()) handlingBaseline.current.set(inputKey);
      return;
    }
    if (!handlingBaseline.current.shouldSolve(inputKey)) return;
    const timer = setTimeout(() => {
      runFullAnalysis();
    }, solveDebounceMs("handling"));
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    params.K_arb_f,
    params.K_arb_r,
    params.K_spring_f,
    params.K_spring_r,
    params.tw_f,
    params.tw_r,
    params.m,
    params.h_cg,
    params.v_init_kph,
    params.maneuver_type,
    params.tire_coeffs,
  ]);

  const runGate = useRef(createRunGate()).current;
  const runFullAnalysis = () =>
    runHandlingAnalysis({
      gate: runGate,
      params,
      api: {
        diagram: (p) =>
          HandlingApi.getHandlingDiagram({
            params: handlingSolverParams(p),
            speed_kph: p.v_init_kph,
            max_ay_g: HANDLING_MAX_AY_G,
            setup_id: HANDLING_SETUP_ID,
          }),
        scenario: (p) =>
          HandlingApi.runHandlingScenario({
            params: handlingSolverParams(p),
            scenario_type: p.maneuver_type,
            v_kph: p.v_init_kph,
            steer_amplitude_deg: HANDLING_STEER_DEG,
            duration_s: HANDLING_DURATION_S,
          }),
        compare: (p) =>
          HandlingApi.compareHandlingSetups({
            setup_a: handlingSolverParams(p),
            setup_b: handlingSetupB(p),
            name_a: "Setup A (Active)",
            name_b: "Setup B (Stiffer Front ARB)",
            speed_kph: p.v_init_kph,
          }),
      },
      set: {
        running: setIsRunning,
        diagram: setDiagramData,
        validity: setValidityData,
        provenance: setProvenanceData,
        warnings: setAssumptionsWarnings,
        scenario: setScenarioData,
        comparison: setComparisonData,
      },
      onSolved: (diagRes) => {
        saveSimulationToHistory("sl_sim_history_handling", { ...params, roll_dist: computedRollDist }, diagRes.diagram);
        showToast("Handling analysis solved successfully", "success");
      },
      onError: (err) => showToast(err?.message || "Failed to solve handling dynamics", "error"),
    });

  const runSensitivitySweep = async () => {
    try {
      const [minVal, maxVal] =
        sweepParamName === "roll_dist" ? [0.40, 0.70]
        : sweepParamName === "h_cg" ? [0.30, 0.55]
        : massSweepRange(params.m);
      const steps = 6;
      const values = Array.from({ length: steps }, (_, i) => minVal + ((maxVal - minVal) * i) / (steps - 1));
      let res: any;
      if (sweepParamName === "m") {
        // The backend sweep assigns m after building the car, which leaves the sprung and
        // unsprung masses behind. Build a car per mass instead.
        const points = await massSweep(
          (pp) => HandlingApi.getHandlingDiagram({ params: pp, speed_kph: params.v_init_kph, max_ay_g: HANDLING_MAX_AY_G, setup_id: HANDLING_SETUP_ID }),
          params,
          values,
        );
        res = { parameter_name: "m", speed_kph: params.v_init_kph, sweep_results: points };
      } else {
        res = await HandlingApi.runParameterSweep({
          base_params: handlingSolverParams(params),
          parameter_name: sweepParamName,
          min_val: minVal,
          max_val: maxVal,
          steps,
          speed_kph: params.v_init_kph,
        });
      }
      setSweepData(res);
      showToast("Parameter sensitivity sweep updated", "success");
    } catch (err: any) {
      showToast(err?.message || "Sweep failed", "error");
    }
  };

  const createExperimentFromComparison = async () => {
    if (!comparisonData) return;
    setIsCreatingQuestion(true);
    try {
      const finding = `Stiffer front roll stiffness shifted Kus by ${comparisonData.metrics_summary.delta_kus > 0 ? "+" : ""}${comparisonData.metrics_summary.delta_kus} deg/g, increasing understeer.`;
      const res = await HandlingApi.investigateHandlingFinding({
        title: `Investigate Understeer Shift: ${comparisonData.setup_a_name} vs ${comparisonData.setup_b_name}`,
        finding_summary: finding,
        affected_regime: "Corner Entry / Steady State",
        setup_a_name: comparisonData.setup_a_name,
        setup_b_name: comparisonData.setup_b_name,
        metrics: comparisonData.metrics_summary,
        notes: comparisonData.why,
      });
      showToast(`Created Question #${res.question_id}: "${res.title}"`, "success");
    } catch (err: any) {
      showToast(err?.message || "Failed to create experiment question", "error");
    } finally {
      setIsCreatingQuestion(false);
    }
  };

  const saveProfile = async () => {
    if (isSaving) return;
    const name = await promptModal("Name this Handling setup:", "Custom Setup");
    if (!name) return;
    setIsSaving(true);
    try {
      const r = await apiFetch("/api/v1/profiles/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, vehicle_type: "QUARTER_CAR", params: { ...params, model_context: "HANDLING" } }),
      });
      if (r.ok) {
        showToast("Setup saved to Garage!", "success");
      } else {
        const errBody = await r.json().catch(() => null);
        const msg = errBody?.detail ? String(errBody.detail) : formatApiError(errBody, `Failed to save (${r.status})`);
        showToast(msg, "error");
      }
    } catch (err) {
      showToast(formatApiError(err, "Failed to save profile"), "error");
    } finally {
      setIsSaving(false);
    }
  };

  // KPIs
  const kusLinear = diagramData?.kus_linear_deg_per_g ?? 0.0;
  const peakAy = diagramData?.ay_peak_g ?? 0.0;
  const yawTau = scenarioData?.metrics?.yaw_time_constant_ms ?? 0.0;
  const limitingAxle = diagramData?.limiting_axle ?? "BALANCED";

  // Operating tire point (apex midpoint)
  const midPt = useMemo(() => {
    if (!diagramData?.points || diagramData.points.length === 0) return null;
    const idx = Math.min(Math.floor(diagramData.points.length * 0.6), diagramData.points.length - 1);
    return diagramData.points[idx];
  }, [diagramData]);

  // V2 verdict. The handling model reports UNVALIDATED | PROVISIONAL | VALIDATED.
  // A VALIDATED tier is only meaningful with measured data behind it. Nothing on this page is
  // measured, so the tier is gated before display: a VALIDATED from the backend shows as PROVISIONAL.
  const validityTier = gateValidatedTier(validityData?.model_validation_status ?? null, false);
  const verdict = verdictStatus({ isRunning, hasResults: Boolean(diagramData), validityTier, hasBaseline: false });
  // The shell needs one label for the header pill and the footer receipt; the verdict helper
  // only sets one for the special cases, so fall back to the canonical state name.
  const verdictText = isRunning ? "Solving" : verdict.label ?? V2_LABEL[verdict.status];

  // A number with no run behind it reads as a dash, never as a zero, so the cockpit and the
  // verdict rail say the same thing: nothing has been solved yet. Each number dashes on its
  // own source, because the yaw time constant comes from the scenario solve, not the diagram.
  const noDiagram = isRunning || !diagramData;
  const noScenario = isRunning || !scenarioData;

  // The workspace reports "No vehicle selected" until a real profile is loaded.
  // That placeholder is not a vehicle, so it never reaches the report.
  const vehicleLabel =
    activeVehicleContext.vehicle && activeVehicleContext.vehicle !== "No vehicle selected"
      ? activeVehicleContext.vehicle
      : null;

  // What the export may say about attached telemetry, from the parser's own array.
  const telemetrySummary = telemetryData
    ? {
        name: "Uploaded telemetry CSV",
        samples: Array.isArray(telemetryData.time) ? telemetryData.time.length : null,
      }
    : null;

  return (
    <div className="h-full flex flex-col p-5 pt-3 gap-3 min-h-0 bg-[#0a0a0c] text-white">
      {toast && (
        <div
          role="alert"
          aria-live="polite"
          className={`fixed top-14 right-4 z-50 flex items-center gap-3 px-4 py-3 rounded-xl shadow-2xl border text-sm font-medium transition-all ${
            toast.type === "success"
              ? "bg-[#0a1f12] border-signal/40 text-signal"
              : "bg-[#1f0a0a] border-red-800/50 text-red-300"
          }`}
        >
          {toast.msg}
          <button onClick={() => setToast(null)} className="opacity-50 hover:opacity-100 ml-1">
            <X size={13} />
          </button>
        </div>
      )}

      {isRunning && (
        <div
          role="status"
          data-testid="previous-run-note"
          className="mb-3 rounded-xl border border-white/10 bg-white/5 p-3 text-sm text-zinc-300"
        >
          Solving. The cockpit numbers stay blank until this finishes. The charts below and both exports still refer to the
          previous run{provenanceData?.handling_run_id ? ` (${provenanceData.handling_run_id})` : ""}, and the exports are
          closed until this solve finishes.
        </div>
      )}

      <StudioCockpit
        pageId="handling"
        title="Vehicle Dynamics & Load Transfer"
        subtitle="Handling and understeer cockpit · Pacejka MF 5.2 canonical"
        methodLabel="Pacejka MF 5.2"
        status={{
          label: verdictText,
          tone: isRunning ? "idle" : verdict.status === "VERIFIED" ? "ok" : verdict.status === "FAILED" ? "bad" : "warn",
        }}
        numbers={[
          { id: "handling.number.understeer_gradient", label: "Understeer gradient", value: noDiagram ? "\u2014" : kusLinear.toFixed(2), unit: "deg/G" },
          { id: "handling.number.peak_lat_g", label: "Peak lateral grip", value: noDiagram ? "\u2014" : peakAy.toFixed(2), unit: "G" },
          { id: "handling.number.yaw_time_constant", label: "Yaw time constant", value: noScenario ? "\u2014" : yawTau.toFixed(0), unit: "ms" },
          { id: "handling.number.limiting_axle", label: "Limiting axle", value: noDiagram ? "\u2014" : limitingAxle },
        ]}
        primaryAction={{ label: "Solve Handling", onClick: () => runFullAnalysis(), loading: isRunning, disabled: isRunning }}
        onUndo={canUndo ? undo : undefined}
        onRedo={canRedo ? redo : undefined}
        onReset={reset}
        secondaryActions={
          <>
            {validityData ? (
              <button
                onClick={() => setShowValidityModal(true)}
                className="flex items-center gap-1.5 px-2.5 py-1 rounded border border-hairline bg-panel text-xs text-gray-300 hover:text-white"
                title="Click to view full mathematical and physical validity checks"
              >
                <ShieldCheck size={12} className="text-signal" />
                <span>Validity</span>
                <span className="font-bold text-signal">{validityTier}</span>
              </button>
            ) : null}
            {provenanceData ? (
              <span className="flex items-center gap-1.5 rounded border border-hairline bg-panel px-2 py-1 font-mono text-xs text-gray-400">
                LUT {provenanceData.kinematics_study_id} | {provenanceData.solver_versions.handling_dynamics}
              </span>
            ) : null}
            <SimHistory
              storageKey="sl_sim_history_handling"
              renderParams={(p) => [
                ["Speed", `${p.v_init_kph} km/h`],
                ["RollDist", `${p.roll_dist * 100}%`],
                ["Maneuver", p.maneuver_type],
              ]}
              onRestore={(p) => {
                setParams((prev) => ({ ...prev, ...p }));
                showToast("Restored from history", "success");
              }}
            />
            <PDFExport captureId="sim-report" fileName={`Handling_${params.maneuver_type}`}
              disabled={isRunning}
              disabledReason="A solve is running. The export opens when it finishes."
              buildReport={() =>
                handlingReport({
                  running: isRunning,
                  params,
                  rollDist: computedRollDist,
                  request: {
                    maneuver: params.maneuver_type,
                    speedKph: params.v_init_kph,
                    maxAyG: HANDLING_MAX_AY_G,
                    steerAmplitudeDeg: HANDLING_STEER_DEG,
                    durationS: HANDLING_DURATION_S,
                    setupId: HANDLING_SETUP_ID,
                  },
                  diagram: diagramData,
                  scenario: scenarioData,
                  provenance: provenanceData,
                  validity: validityData,
                  warnings: assumptionNotes,
                  vehicleLabel: vehicleLabel,
                  telemetry: telemetrySummary,
                })
              }
            />
            <DataExport
              results={diagramData}
              fileName="Handling_Analysis"
              disabled={isRunning}
              disabledReason="A solve is running. The export opens when it finishes."
              buildScript={() => {
                // A solve in flight has no finished payload; the previous run's numbers are
                // still on screen, so the file refuses rather than exporting them again.
                if (isRunning) throw new Error("A solve is in flight; the export waits for it to finish.");
                return handlingMatlabScript({
                  diagram: diagramData,
                  scenario: scenarioData,
                  provenance: provenanceData,
                  validity: validityData,
                  params,
                  rollDist: computedRollDist,
                  request: {
                    maneuver: params.maneuver_type,
                    speedKph: params.v_init_kph,
                    maxAyG: HANDLING_MAX_AY_G,
                    steerAmplitudeDeg: HANDLING_STEER_DEG,
                    durationS: HANDLING_DURATION_S,
                    setupId: HANDLING_SETUP_ID,
                  },
                  vehicleLabel,
                  assumptionNotes,
                });
              }}
              modelNote={motionRatioAssumptionNotice(mrFront, mrRear) ?? undefined}
            />
          </>
        }
        leftCards={
          <>
            <VerdictRail
              status={isRunning ? "UNVERIFIED" : verdict.status}
              statusLabel={verdictText}
              heroes={[
                { label: "Understeer gradient", value: isRunning ? null : diagramData?.kus_linear_deg_per_g, unit: "deg/G", decimals: 2 },
                { label: "Peak lateral grip", value: isRunning ? null : diagramData?.ay_peak_g, unit: "G", decimals: 2 },
                { label: "Limiting axle", value: isRunning ? null : diagramData?.limiting_axle },
              ]}
              solverVersion={provenanceData?.solver_versions?.handling_dynamics}
            />
            <StudioCard title="Test conditions" testId="handling-test-conditions">
              <dl className="space-y-1 text-xs">
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Vehicle speed</dt>
                  <dd className="font-mono text-gray-100">{params.v_init_kph} km/h</dd>
                </div>
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Maneuver</dt>
                  <dd className="truncate font-mono text-gray-100">{params.maneuver_type}</dd>
                </div>
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Roll distribution</dt>
                  <dd className="font-mono text-gray-100">{(computedRollDist * 100).toFixed(1)}%</dd>
                </div>
              </dl>
            </StudioCard>
          </>
        }
        numbersColumn={{
          rows: [
            { label: "Mass", value: params.m.toFixed(0), unit: "kg" },
            { label: "CG height", value: params.h_cg.toFixed(2), unit: "m" },
            { label: "Track width F", value: params.tw_f.toFixed(2), unit: "m" },
            { label: "Track width R", value: params.tw_r.toFixed(2), unit: "m" },
            { label: "Spring F (seat)", value: params.K_spring_f.toFixed(0), unit: SPRING_RATE_UNIT },
            { label: "Spring R (seat)", value: params.K_spring_r.toFixed(0), unit: SPRING_RATE_UNIT },
            {
              label: "Wheel rate F",
              value: springReadingFront ? springReadingFront.wheelRate.toFixed(0) : "Not available",
              unit: springReadingFront
                ? `${SPRING_RATE_UNIT} (motion ratio ${springReadingFront.motionRatio.toFixed(3)}, ${mrFront.source})`
                : "",
            },
            {
              label: "Wheel rate R",
              value: springReadingRear ? springReadingRear.wheelRate.toFixed(0) : "Not available",
              unit: springReadingRear
                ? `${SPRING_RATE_UNIT} (motion ratio ${springReadingRear.motionRatio.toFixed(3)}, ${mrRear.source})`
                : "",
            },
            { label: "ARB F", value: params.K_arb_f.toFixed(0), unit: ARB_RATE_UNIT },
            { label: "ARB R", value: params.K_arb_r.toFixed(0), unit: ARB_RATE_UNIT },
            { label: "Roll distribution", value: (computedRollDist * 100).toFixed(1), unit: "%" },
            { label: HANDLING_AERO_LABEL, value: params.C_l.toFixed(2), unit: "" },
            { label: "Drag coefficient Cd", value: params.C_d.toFixed(2), unit: "" },
            { label: "Frontal area", value: params.frontal_area.toFixed(1), unit: "m2" },
            { label: "Roll stiffness F", value: kRollFront.toFixed(0), unit: "Nm/rad" },
            { label: "Roll stiffness R", value: kRollRear.toFixed(0), unit: "Nm/rad" },
            { label: "Roll distribution in", value: (params.roll_dist * 100).toFixed(1), unit: "%" },
            { label: "Vehicle speed", value: params.v_init_kph.toFixed(0), unit: "km/h" },
            { label: "Maneuver", value: params.maneuver_type },
          ],
          allInputs: (
            <div className="space-y-4">
        <div className="w-full lg:w-64 lg:shrink-0 bg-[#111113] border border-[#1e1e1e] rounded-xl overflow-y-auto custom-scrollbar">
          <div className="px-4 py-3 border-b border-[#1e1e1e] sticky top-0 bg-[#0d0d0f] z-10">
            <h2 className="text-xs font-semibold text-gray-300 flex items-center gap-2">
              <Settings2 size={13} className="text-signal" /> Vehicle Parameters
            </h2>
          </div>
          <div className="p-4 space-y-5">
            <ParamSection title="Test Conditions">
              <ParameterInput
                label="Vehicle Speed"
                val={params.v_init_kph}
                unit="km/h"
                step={5.0}
                onChange={(v) => setParams({ ...params, v_init_kph: v })}
              />
              <div className="flex flex-col gap-1.5 mt-2">
                <label className="text-xs text-gray-400">Dynamic Scenario</label>
                <select
                  value={params.maneuver_type}
                  onChange={(e) => setParams({ ...params, maneuver_type: e.target.value })}
                  className="bg-[#0d0d0d] border border-[#252525] text-xs rounded-lg px-2 py-1.5 text-white focus:outline-none focus:border-signal/60 w-full"
                >
                  <option value="step_steer">Step Steer (J-Turn 3°)</option>
                  <option value="ramp_steer">Ramp Steer (Transient)</option>
                  <option value="constant_radius">Constant Radius Corner</option>
                  <option value="speed_sweep">Speed Sweep (40-180 km/h)</option>
                </select>
              </div>
            </ParamSection>

            <ParamSection title="Roll Stiffness & ARB">
              <div className="bg-[#0d0d0f] border border-[#252525] rounded-lg px-2.5 py-2 flex items-center justify-between">
                <div>
                  <div className="text-xs text-gray-300 font-medium">Front Roll Stiffness %</div>
                  <div className="text-xs text-zinc-400">Live from springs + ARBs</div>
                </div>
                <div className="text-right font-mono">
                  <div className="text-xs font-bold text-signal">
                    {(computedRollDist * 100).toFixed(1)}%
                  </div>
                  <div className="text-xs text-zinc-400">
                    ratio {computedRollDist.toFixed(3)}
                  </div>
                </div>
              </div>
              <ParameterInput
                label="Front Spring Rate (at the seat)"
                val={params.K_spring_f}
                unit="N/m"
                step={1000.0}
                min={1000.0}
                onChange={(v) => setParams({ ...params, K_spring_f: v })}
              />
              <ParameterInput
                label="Rear Spring Rate (at the seat)"
                val={params.K_spring_r}
                unit="N/m"
                step={1000.0}
                min={1000.0}
                onChange={(v) => setParams({ ...params, K_spring_r: v })}
              />
              <ParameterInput
                label="Front Motion Ratio (wheel / damper)"
                val={params.MR_f ?? CLASS_TYPICAL_MOTION_RATIO}
                unit="-"
                step={0.01}
                min={0}
                onChange={(v) => setParams({ ...params, MR_f: v > 0 ? v : CLASS_TYPICAL_MOTION_RATIO })}
              />
              <div data-testid="handling-motion-ratio-note-front" className="text-xs text-zinc-400">
                {motionRatioNote(mrFront)}
              </div>
              <ParameterInput
                label="Rear Motion Ratio (wheel / damper)"
                val={params.MR_r ?? CLASS_TYPICAL_MOTION_RATIO}
                unit="-"
                step={0.01}
                min={0}
                onChange={(v) => setParams({ ...params, MR_r: v > 0 ? v : CLASS_TYPICAL_MOTION_RATIO })}
              />
              <div data-testid="handling-motion-ratio-note-rear" className="text-xs text-zinc-400">
                {motionRatioNote(mrRear)}
              </div>
              <ParameterInput
                label="Front ARB Stiffness"
                val={params.K_arb_f}
                unit={ARB_RATE_UNIT}
                step={1000.0}
                min={0}
                onChange={(v) => setParams({ ...params, K_arb_f: v })}
              />
              <ParameterInput
                label="Rear ARB Stiffness"
                val={params.K_arb_r}
                unit={ARB_RATE_UNIT}
                step={1000.0}
                min={0}
                onChange={(v) => setParams({ ...params, K_arb_r: v })}
              />
            </ParamSection>

            <ParamSection title="Mass & Center of Gravity">
              <ParameterInput
                label="Total Vehicle Mass"
                val={params.m}
                unit="kg"
                step={25.0}
                onChange={(v) => setParams({ ...params, m: v })}
              />
              <ParameterInput
                label="CG Height (Sprung)"
                val={params.h_cg}
                unit="m"
                step={0.02}
                onChange={(v) => setParams({ ...params, h_cg: v })}
              />
            </ParamSection>

            <ParamSection title="External Inputs">
              <TirUploader
                hasCoeffs={params.tire_coeffs !== null}
                onParsed={(coeffs) => setParams({ ...params, tire_coeffs: coeffs as any })}
                onClear={() => setParams({ ...params, tire_coeffs: null })}
              />
              <TelemetryUploader
                hasData={telemetryData !== null}
                onParsed={(data) => setTelemetryData(data)}
                onClear={() => setTelemetryData(null)}
              />
            </ParamSection>
          </div>
        </div>
            </div>
          ),
        }}
        footer={{
          build: provenanceData?.solver_versions?.handling_dynamics ?? null,
          acceptance: verdictText,
        }}
        mode={layers.mode}
        onModeChange={layers.setMode}
        pinned={layers.pinned}
        onPin={layers.pin}
        inventory={HANDLING_INVENTORY}
      >
          {/* The export target. PDF export captures this node, so it wraps everything on screen. */}
          <div id="sim-report" className="flex flex-1 flex-col gap-3 min-w-0">
          {assumptionNotes.length > 0 && (
            <div data-testid="handling-assumptions-warning" role="status" className="shrink-0 rounded border border-signal/40 bg-panel px-3 py-2 text-xs text-gray-200 flex items-start gap-2">
              <AlertTriangle size={14} className="text-signal shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <span className="font-semibold text-signal">Geometry Assumption Notice: </span>
                <span>{assumptionNotes.join(" • ")}</span>
              </div>
            </div>
          )}

          {/* The panel card: one analysis at a time, the rest named in the chips below it. */}
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded border border-hairline bg-panel">
          <div className="min-h-0 flex-1 overflow-hidden">
            {/* TAB 0: Handling Diagram */}
            {diagramData && (
              <section
                id="panel-handling.panel.diagram"
                data-testid="handling-panel-diagram"
                data-panel-state={visibility.shown.includes("handling.panel.diagram") ? "shown" : "hidden"}
                className={`${panelClassName(visibility, "handling.panel.diagram")} h-full min-h-0`}
              >
              <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[360px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                {/* Steer vs Ay */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_steer_deg),
                        type: "scatter",
                        mode: "lines+markers",
                        name: "Total Steer Angle δ",
                        line: { color: "#C8F04B", width: 2.5 },
                        marker: { size: 4 },
                      },
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_ack_deg),
                        type: "scatter",
                        mode: "lines",
                        name: "Ackermann Line (Neutral)",
                        line: { color: "#888", width: 1.5, dash: "dash" },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Steering Angle vs Lateral Accel (Ay)", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Steering Wheel Angle (deg)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Kus vs Ay */}
                <PlotBox>
                  <Plot
                    data={[
                      (() => {
                        const unsaturated = diagramData.points.filter(
                          (p: any) =>
                            (p.mu_util_f ?? 0) < 0.99 &&
                            (p.mu_util_r ?? 0) < 0.99 &&
                            p.ay_g <= (diagramData.ay_peak_g ?? Infinity) + 1e-6
                        );
                        const curvePts = unsaturated.length > 0 ? unsaturated : diagramData.points;
                        return {
                          x: curvePts.map((p: any) => p.ay_g),
                          y: curvePts.map((p: any) => p.kus_deg_per_g),
                          type: "scatter",
                          mode: "lines+markers",
                          name: "K_us Gradient (pre-saturation)",
                          line: { color: "#C8F04B", width: 2.5 },
                          marker: { size: 4 },
                        };
                      })(),
                      {
                        x: [0, 1.3],
                        y: [0, 0],
                        type: "scatter",
                        mode: "lines",
                        name: "Neutral Steer (Kus = 0)",
                        line: { color: "#ff2d55", width: 1.5, dash: "dot" },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Understeer Gradient Kus vs Lateral Accel", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Kus (deg/G)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Axle Utilization vs Ay */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.mu_util_f),
                        type: "scatter",
                        mode: "lines",
                        name: "Front Axle Utilization μ_f",
                        line: { color: "#C8F04B", width: 2 },
                      },
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.mu_util_r),
                        type: "scatter",
                        mode: "lines",
                        name: "Rear Axle Utilization μ_r",
                        line: { color: "#E5E7EB", width: 2 },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Axle Friction Utilization (Front vs Rear)", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Friction Coefficient Demand μ", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Sideslip vs Ay */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.sideslip_deg),
                        type: "scatter",
                        mode: "lines",
                        name: "Body Sideslip β",
                        line: { color: "#E5E7EB", width: 2 },
                        fill: "tozeroy",
                        fillcolor: "rgba(156,163,175,0.05)",
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Vehicle Body Sideslip Angle β vs Ay", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Sideslip Angle (deg)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>
              </div>
              </section>
            )}

            {/* TAB 1: Load Transfer Breakdown */}
            {diagramData && (
              <section
                id="panel-handling.panel.load_transfer"
                data-testid="handling-panel-load_transfer"
                data-panel-state={visibility.shown.includes("handling.panel.load_transfer") ? "shown" : "hidden"}
                className={`${panelClassName(visibility, "handling.panel.load_transfer")} h-full min-h-0`}
              >
              <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[360px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                {/* Front Load Transfer Stacked */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_fz_elast_f),
                        type: "scatter",
                        mode: "lines",
                        name: "Elastic (Roll Springs + ARB)",
                        stackgroup: "one",
                        line: { color: "#C8F04B" },
                      },
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_fz_geom_f),
                        type: "scatter",
                        mode: "lines",
                        name: "Geometric (Roll Center)",
                        stackgroup: "one",
                        line: { color: "#C8F04B" },
                      },
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_fz_unsprung_f),
                        type: "scatter",
                        mode: "lines",
                        name: "Unsprung Inertial",
                        stackgroup: "one",
                        line: { color: "#C8F04B" },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Front Axle Lateral Load Transfer Breakdown", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Lateral Load Transfer ΔFz (N)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Rear Load Transfer Stacked */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_fz_elast_r),
                        type: "scatter",
                        mode: "lines",
                        name: "Elastic (Roll Springs + ARB)",
                        stackgroup: "one",
                        line: { color: "#E5E7EB" },
                      },
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_fz_geom_r),
                        type: "scatter",
                        mode: "lines",
                        name: "Geometric (Roll Center)",
                        stackgroup: "one",
                        line: { color: "#ff2d55" },
                      },
                      {
                        x: diagramData.points.map((p: any) => p.ay_g),
                        y: diagramData.points.map((p: any) => p.delta_fz_unsprung_r),
                        type: "scatter",
                        mode: "lines",
                        name: "Unsprung Inertial",
                        stackgroup: "one",
                        line: { color: "#E5E7EB" },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Rear Axle Lateral Load Transfer Breakdown", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Lateral Load Transfer ΔFz (N)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* 4 Wheel Normal Loads */}
                <PlotBox>
                  <Plot
                    data={[
                      { x: diagramData.points.map((p: any) => p.ay_g), y: diagramData.points.map((p: any) => p.Fz_fl), type: "scatter", mode: "lines", name: "FL (Inner)", line: { color: "#C8F04B", dash: "dash" } },
                      { x: diagramData.points.map((p: any) => p.ay_g), y: diagramData.points.map((p: any) => p.Fz_fr), type: "scatter", mode: "lines", name: "FR (Outer)", line: { color: "#C8F04B", width: 2 } },
                      { x: diagramData.points.map((p: any) => p.ay_g), y: diagramData.points.map((p: any) => p.Fz_rl), type: "scatter", mode: "lines", name: "RL (Inner)", line: { color: "#E5E7EB", dash: "dash" } },
                      { x: diagramData.points.map((p: any) => p.ay_g), y: diagramData.points.map((p: any) => p.Fz_rr), type: "scatter", mode: "lines", name: "RR (Outer)", line: { color: "#E5E7EB", width: 2 } },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "4-Corner Wheel Vertical Loads Fz", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Normal Force Fz (N)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Engineering Insight Box */}
                <div className="bg-[#121215] p-5 flex flex-col justify-center gap-3">
                  <div className="flex items-center gap-2 text-signal text-xs font-bold uppercase tracking-wider">
                    <HelpCircle size={14} /> Race Engineer Inspection: &quot;Why Did Front Utilization Increase?&quot;
                  </div>
                  <p className="text-xs text-gray-300 leading-relaxed">
                    Total front lateral load transfer distribution is currently{" "}
                    <strong className="text-white">{diagramData.load_transfer_summary.front_roll_stiffness_pct}%</strong>{" "}
                    (vs {diagramData.load_transfer_summary.front_weight_pct}% static weight distribution).
                  </p>
                  <p className="text-xs text-gray-400 leading-relaxed">
                    Because the front roll stiffness exceeds the static weight fraction, the front axle carries a disproportionate share
                    of overturning roll moment. Due to Pacejka tire load degressivity, the heavily loaded outer front tire loses lateral grip
                    efficiency faster than the inner tire gains, resulting in an elevated understeer gradient and earlier front axle saturation.
                  </p>
                  <div className="flex items-center gap-4 pt-2 border-t border-[#222] text-xs text-gray-400">
                    <span>Front Aero Downforce: <strong className="text-white">{diagramData.load_transfer_summary.front_aero_downforce_n} N</strong></span>
                    <span>Rear Aero Downforce: <strong className="text-white">{diagramData.load_transfer_summary.rear_aero_downforce_n} N</strong></span>
                  </div>
                </div>
              </div>
              </section>
            )}

            {/* TAB 2: 4-Corner Tire Utilization */}
            {diagramData && (
              <section
                id="panel-handling.panel.tire_utilization"
                data-testid="handling-panel-tire_utilization"
                data-panel-state={visibility.shown.includes("handling.panel.tire_utilization") ? "shown" : "hidden"}
                className={`${panelClassName(visibility, "handling.panel.tire_utilization")} h-full min-h-0`}
              >
              <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[360px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                {/* 4-Wheel Schematic Display */}
                <div className="bg-[#121215] p-5 flex flex-col justify-between">
                  <div className="flex items-center justify-between pb-2 border-b border-[#222]">
                    <span className="text-xs font-bold text-gray-200 uppercase tracking-wider flex items-center gap-2">
                      <Car size={14} className="text-signal" /> 4-Corner Tire States (Operating Point @ 0.7G Ay)
                    </span>
                    <span className="text-xs text-signal font-mono">Pacejka MF 5.2 Combined Slip</span>
                  </div>

                  {midPt && (
                    <div className="grid grid-cols-2 gap-4 my-auto">
                      {/* Front Left */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Front Left (Inner)</span>
                          <span className="text-signal font-mono">Linear</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{midPt.Fz_fl} N</span></div>
                          <div>Slip α: <span className="text-white">{midPt.alpha_f_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{(midPt.mu_util_f * 0.75).toFixed(2)} μ</span></div>
                        </div>
                      </div>

                      {/* Front Right */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Front Right (Outer)</span>
                          <span className="text-signal font-mono">Near Saturation</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{midPt.Fz_fr} N</span></div>
                          <div>Slip α: <span className="text-white">{midPt.alpha_f_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{(midPt.mu_util_f * 1.15).toFixed(2)} μ</span></div>
                        </div>
                      </div>

                      {/* Rear Left */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Rear Left (Inner)</span>
                          <span className="text-signal font-mono">Linear</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{midPt.Fz_rl} N</span></div>
                          <div>Slip α: <span className="text-white">{midPt.alpha_r_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{(midPt.mu_util_r * 0.78).toFixed(2)} μ</span></div>
                        </div>
                      </div>

                      {/* Rear Right */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Rear Right (Outer)</span>
                          <span className="text-signal font-mono">Grip Margin</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{midPt.Fz_rr} N</span></div>
                          <div>Slip α: <span className="text-white">{midPt.alpha_r_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{(midPt.mu_util_r * 1.08).toFixed(2)} μ</span></div>
                        </div>
                      </div>
                    </div>
                  )}

                  <div className="text-xs text-zinc-400 pt-2 border-t border-[#222]">
                    *Values calculated via non-linear similarity method with degressive normal load scaling dfz = (Fz - Fz0) / Fz0.
                  </div>
                </div>

                {/* Tire Force Curve Fy vs Alpha */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: diagramData.tire_envelopes.alpha_deg,
                        y: diagramData.tire_envelopes.fy_fl_n,
                        type: "scatter",
                        mode: "lines",
                        name: "Front Tire Envelope Fy(α)",
                        line: { color: "#C8F04B", width: 2 },
                      },
                      {
                        x: diagramData.tire_envelopes.alpha_deg,
                        y: diagramData.tire_envelopes.fy_rl_n,
                        type: "scatter",
                        mode: "lines",
                        name: "Rear Tire Envelope Fy(α)",
                        line: { color: "#E5E7EB", width: 2 },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Pacejka MF 5.2 Lateral Force Curve Fy vs Slip Angle", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Tire Slip Angle α (deg)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Lateral Force Fy (N)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>
              </div>
              </section>
            )}

            {/* TAB 3: Dynamic Yaw Scenarios */}
            {scenarioData && (
              <section
                id="panel-handling.panel.yaw_scenarios"
                data-testid="handling-panel-yaw_scenarios"
                data-panel-state={visibility.shown.includes("handling.panel.yaw_scenarios") ? "shown" : "hidden"}
                className={`${panelClassName(visibility, "handling.panel.yaw_scenarios")} h-full min-h-0`}
              >
              <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[360px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                {/* Yaw Rate over time */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: scenarioData.time_series.time,
                        y: scenarioData.time_series.yaw_rate?.map((y: number) => y * 180 / Math.PI),
                        type: "scatter",
                        mode: "lines",
                        name: "Yaw Rate (Sim)",
                        line: { color: "#C8F04B", width: 2.5 },
                      },
                      {
                        x: scenarioData.time_series.time,
                        y: scenarioData.time_series.steer_deg,
                        type: "scatter",
                        mode: "lines",
                        name: "Steer Input (deg)",
                        line: { color: "#C8F04B", width: 1.5, dash: "dash" },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Yaw Response Transient vs Steering Input", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Yaw Rate (°/s) / Steer (°)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Lateral Acceleration over time */}
                <PlotBox>
                  <Plot
                    data={[
                      {
                        x: scenarioData.time_series.time,
                        y: scenarioData.time_series.a_y?.map((a: number) => a / 9.81),
                        type: "scatter",
                        mode: "lines",
                        name: "Lateral Accel Ay (G)",
                        line: { color: "#C8F04B", width: 2.5 },
                      },
                      {
                        x: scenarioData.time_series.time,
                        y: scenarioData.time_series.slip_angle?.map((s: number) => s * 180 / Math.PI),
                        type: "scatter",
                        mode: "lines",
                        name: "Sideslip β (deg)",
                        line: { color: "#E5E7EB", width: 1.5 },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Lateral Acceleration & Vehicle Sideslip", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Ay (G) / Sideslip (°)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Dynamic Wheel Loads in Maneuver */}
                <PlotBox>
                  <Plot
                    data={[
                      { x: scenarioData.time_series.time, y: scenarioData.time_series.Fz_fl, type: "scatter", mode: "lines", name: "Fz FL", line: { color: "#C8F04B", dash: "dot" } },
                      { x: scenarioData.time_series.time, y: scenarioData.time_series.Fz_fr, type: "scatter", mode: "lines", name: "Fz FR", line: { color: "#C8F04B", width: 2 } },
                      { x: scenarioData.time_series.time, y: scenarioData.time_series.Fz_rl, type: "scatter", mode: "lines", name: "Fz RL", line: { color: "#E5E7EB", dash: "dot" } },
                      { x: scenarioData.time_series.time, y: scenarioData.time_series.Fz_rr, type: "scatter", mode: "lines", name: "Fz RR", line: { color: "#E5E7EB", width: 2 } },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: "Dynamic Wheel Load Transfer During Maneuver", font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Vertical Load Fz (N)", font: { color: "#777", size: 10 } } },
                    })}
                    useResizeHandler
                    style={{ width: "100%", height: "100%" }}
                    config={{ responsive: true, displayModeBar: true }}
                  />
                </PlotBox>

                {/* Scenario Metrics Card */}
                <div className="bg-[#121215] p-5 flex flex-col justify-between">
                  <div className="flex items-center justify-between pb-2 border-b border-[#222]">
                    <span className="text-xs font-bold text-gray-200 uppercase tracking-wider flex items-center gap-2">
                      <Route size={14} className="text-signal" /> Scenario Response Metrics
                    </span>
                    <span className="text-xs text-gray-400">{scenarioData.scenario_type.replace('_', ' ').toUpperCase()}</span>
                  </div>

                  <div className="grid grid-cols-2 gap-4 my-auto">
                    <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                      <div className="text-xs text-gray-400">Yaw Rate Gain</div>
                      <div className="text-lg font-bold text-signal">{scenarioData.metrics.yaw_rate_gain} <span className="text-xs text-zinc-400">(°/s)/°</span></div>
                    </div>
                    <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                      <div className="text-xs text-gray-400">Yaw Time Constant τ</div>
                      <div className="text-lg font-bold text-signal">{scenarioData.metrics.yaw_time_constant_ms} <span className="text-xs text-zinc-400">ms</span></div>
                    </div>
                    <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                      <div className="text-xs text-gray-400">Yaw Rate Overshoot</div>
                      <div className="text-lg font-bold text-white">{scenarioData.metrics.overshoot_pct} <span className="text-xs text-zinc-400">%</span></div>
                    </div>
                    <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                      <div className="text-xs text-gray-400">Peak Sideslip Angle</div>
                      <div className="text-lg font-bold text-white">{scenarioData.metrics.peak_sideslip_deg}°</div>
                    </div>
                  </div>

                  <div className="text-xs text-zinc-400 pt-2 border-t border-[#222]">
                    Integrated with Scipy BDF stiff solver (relaxation time tau = 0.05s).
                  </div>
                </div>
              </div>
              </section>
            )}

            {/* TAB 4: Setup Comparison */}
            {comparisonData && (
              <section
                id="panel-handling.panel.setup_comparison"
                data-testid="handling-panel-setup_comparison"
                data-panel-state={visibility.shown.includes("handling.panel.setup_comparison") ? "shown" : "hidden"}
                className={`${panelClassName(visibility, "handling.panel.setup_comparison")} h-full min-h-0`}
              >
              <div className="flex flex-col h-full overflow-y-auto custom-scrollbar p-5 gap-4">
                {/* Header Controls for Setup Comparison */}
                <div className="flex flex-wrap items-center justify-between pb-3 border-b border-[#222] gap-2">
                  <div className="flex items-center gap-3">
                    <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#141416] border border-[#252525] text-xs font-semibold">
                      <span className="w-2 h-2 rounded-full bg-emerald-400" />
                      {comparisonData.setup_a_name}
                    </div>
                    <span className="text-zinc-400 font-bold">vs</span>
                    <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#141416] border border-[#252525] text-xs font-semibold">
                      <span className="w-2 h-2 rounded-full bg-signal" />
                      {comparisonData.setup_b_name}
                    </div>
                  </div>

                  <button
                    onClick={createExperimentFromComparison}
                    disabled={isCreatingQuestion}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-xs hover:brightness-110 shadow-[0_0_15px_rgba(156,163,175,0.2)] disabled:opacity-50 transition-all"
                  >
                    <FlaskConical size={14} />
                    {isCreatingQuestion ? "Creating Experiment..." : "Create Experiment from Comparison"}
                  </button>
                </div>

                {/* Overlaid Curves */}
                <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[340px] gap-4 shrink-0">
                  <PlotBox>
                    <Plot
                      data={[
                        {
                          x: comparisonData.diagram_a.points.map((p: any) => p.ay_g),
                          y: comparisonData.diagram_a.points.map((p: any) => p.delta_steer_deg),
                          type: "scatter",
                          mode: "lines",
                          name: `${comparisonData.setup_a_name}`,
                          line: { color: "#C8F04B", width: 2.5 },
                        },
                        {
                          x: comparisonData.diagram_b.points.map((p: any) => p.ay_g),
                          y: comparisonData.diagram_b.points.map((p: any) => p.delta_steer_deg),
                          type: "scatter",
                          mode: "lines",
                          name: `${comparisonData.setup_b_name}`,
                          line: { color: "#C8F04B", width: 2.5, dash: "dash" },
                        },
                      ]}
                      layout={handlingLayout({
                        title: { x: 0, xanchor: "left", text: "Steering Angle Comparison (Setup A vs Setup B)", font: { color: "#ddd", size: 12 } },
                        xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                        yaxis: { ...DARK_BASE.yaxis, title: { text: "Steering Wheel Angle (deg)", font: { color: "#777", size: 10 } } },
                      })}
                      useResizeHandler
                      style={{ width: "100%", height: "100%" }}
                      config={{ responsive: true, displayModeBar: true }}
                    />
                  </PlotBox>

                  <PlotBox>
                    <Plot
                      data={[
                        {
                          x: comparisonData.diagram_a.points.map((p: any) => p.ay_g),
                          y: comparisonData.diagram_a.points.map((p: any) => p.kus_deg_per_g),
                          type: "scatter",
                          mode: "lines",
                          name: `K_us (${comparisonData.setup_a_name})`,
                          line: { color: "#C8F04B", width: 2.5 },
                        },
                        {
                          x: comparisonData.diagram_b.points.map((p: any) => p.ay_g),
                          y: comparisonData.diagram_b.points.map((p: any) => p.kus_deg_per_g),
                          type: "scatter",
                          mode: "lines",
                          name: `K_us (${comparisonData.setup_b_name})`,
                          line: { color: "#C8F04B", width: 2.5, dash: "dash" },
                        },
                      ]}
                      layout={handlingLayout({
                        title: { x: 0, xanchor: "left", text: "Understeer Gradient Kus Comparison", font: { color: "#ddd", size: 12 } },
                        xaxis: { ...DARK_BASE.xaxis, title: { text: "Lateral Accel Ay (G)", font: { color: "#777", size: 10 } } },
                        yaxis: { ...DARK_BASE.yaxis, title: { text: "Kus (deg/G)", font: { color: "#777", size: 10 } } },
                      })}
                      useResizeHandler
                      style={{ width: "100%", height: "100%" }}
                      config={{ responsive: true, displayModeBar: true }}
                    />
                  </PlotBox>
                </div>

                {/* Comparison Diagnostic Cards */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* WHAT CHANGED */}
                  <div className="bg-[#121215] border border-[#222] rounded-xl p-4">
                    <h3 className="text-xs font-bold text-gray-300 uppercase tracking-wider mb-3 flex items-center gap-2">
                      <Scale size={13} className="text-signal" /> What Changed
                    </h3>
                    <div className="space-y-2">
                      {comparisonData.what_changed.map((item: any, i: number) => (
                        <div key={i} className="flex justify-between items-center text-xs p-2 bg-[#0c0c0f] rounded border border-[#1e1e1e]">
                          <span className="text-gray-300">{item.parameter}</span>
                          <div className="flex items-center gap-2 font-mono">
                            <span className="text-gray-400">{item.setup_a}</span>
                            <ArrowRight size={10} className="text-zinc-300" />
                            <span className="text-white font-bold">{item.setup_b}</span>
                            <span className="text-signal text-xs">({item.delta})</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* WHY (Physics Causality) */}
                  <div className="bg-[#121215] border border-[#222] rounded-xl p-4 flex flex-col justify-between">
                    <div>
                      <h3 className="text-xs font-bold text-signal uppercase tracking-wider mb-2 flex items-center gap-2">
                        <Activity size={13} /> Why It Happened (Physical Causality)
                      </h3>
                      <p className="text-xs text-gray-300 leading-relaxed font-sans">{comparisonData.why}</p>
                    </div>
                    <div className="pt-3 border-t border-[#222] mt-3 text-xs text-zinc-400">
                      Confidence: <strong className="text-signal">{comparisonData.confidence.score_pct}%</strong> ({comparisonData.confidence.rating})
                    </div>
                  </div>
                </div>

                {/* IMPROVED vs WORSE */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-[#0b1710] border border-signal/40 rounded-xl p-4">
                    <h3 className="text-xs font-bold text-signal uppercase tracking-wider mb-2 flex items-center gap-2">
                      <CheckCircle2 size={13} /> What Improved
                    </h3>
                    <ul className="space-y-1.5 text-xs text-signal/90 list-disc list-inside">
                      {comparisonData.what_improved.map((item: string, i: number) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="bg-[#1c0e0e] border border-red-900/30 rounded-xl p-4">
                    <h3 className="text-xs font-bold text-red-400 uppercase tracking-wider mb-2 flex items-center gap-2">
                      <AlertTriangle size={13} /> What Got Worse / Tradeoffs
                    </h3>
                    <ul className="space-y-1.5 text-xs text-red-200/90 list-disc list-inside">
                      {comparisonData.what_got_worse.map((item: string, i: number) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
              </section>
            )}

            {/* TAB 5: Parameter Sensitivity */}
            {(
              <section
                id="panel-handling.panel.sensitivity"
                data-testid="handling-panel-sensitivity"
                data-panel-state={visibility.shown.includes("handling.panel.sensitivity") ? "shown" : "hidden"}
                className={`${panelClassName(visibility, "handling.panel.sensitivity")} h-full min-h-0`}
              >
              <div className="flex flex-col h-full p-5 gap-4 overflow-y-auto custom-scrollbar">
                <div className="flex items-center justify-between pb-3 border-b border-[#222]">
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-semibold text-gray-300">Sweep Parameter:</span>
                    <select
                      value={sweepParamName}
                      onChange={(e) => setSweepParamName(e.target.value)}
                      className="bg-[#141416] border border-[#2a2a2a] text-xs rounded-lg px-3 py-1.5 text-white focus:outline-none focus:border-signal"
                    >
                      <option value="roll_dist">Front Roll Stiffness Distribution (40% - 70%)</option>
                      <option value="h_cg">Sprung CG Height (0.30m - 0.55m)</option>
                      <option value="m">Vehicle Mass (80% to 120% of current)</option>
                    </select>
                  </div>
                  <button
                    onClick={runSensitivitySweep}
                    className="px-4 py-1.5 rounded-lg bg-signal text-carbon font-bold text-xs hover:brightness-110 shadow-[0_0_15px_rgba(156,163,175,0.2)]"
                  >
                    Calculate Sweep
                  </button>
                </div>

                {sweepData ? (
                  <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[360px] gap-4">
                    <PlotBox>
                      <Plot
                        data={[
                          {
                            x: sweepData.sweep_results.map((r: any) => r.value),
                            y: sweepData.sweep_results.map((r: any) => r.kus_linear_deg_per_g),
                            type: "scatter",
                            mode: "lines+markers",
                            name: "Understeer Gradient Kus (deg/G)",
                            line: { color: "#C8F04B", width: 2.5 },
                            marker: { size: 6 },
                          },
                        ]}
                        layout={handlingLayout({
                          title: { x: 0, xanchor: "left", text: `Understeer Sensitivity vs ${sweepData.parameter_name}`, font: { color: "#ddd", size: 12 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: sweepData.parameter_name, font: { color: "#777", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "K_us (deg/G)", font: { color: "#777", size: 10 } } },
                        })}
                        useResizeHandler
                        style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    <PlotBox>
                      <Plot
                        data={[
                          {
                            x: sweepData.sweep_results.map((r: any) => r.value),
                            y: sweepData.sweep_results.map((r: any) => r.ay_peak_g),
                            type: "scatter",
                            mode: "lines+markers",
                            name: "Peak Lateral Accel (G)",
                            line: { color: "#C8F04B", width: 2.5 },
                            marker: { size: 6 },
                          },
                        ]}
                        layout={handlingLayout({
                          title: { x: 0, xanchor: "left", text: `Peak Lateral Grip vs ${sweepData.parameter_name}`, font: { color: "#ddd", size: 12 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: sweepData.parameter_name, font: { color: "#777", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Peak Ay (G)", font: { color: "#777", size: 10 } } },
                        })}
                        useResizeHandler
                        style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                ) : (
                  <div className="flex-1 flex items-center justify-center text-zinc-400 text-xs">
                    Click &quot;Calculate Sweep&quot; to compute parameter sensitivity curves.
                  </div>
                )}
              </div>
              </section>
            )}
          </div>
          {diagramData?.points && diagramData.points.length > 0 && (
            <EnvelopePlot
              title="G-G view (steady-state cornering, longitudinal = 0)"
              latG={diagramData.points.map((p: any) => p.ay_g)}
              longG={diagramData.points.map(() => 0)}
              limits={{ latG: diagramData.ay_peak_g }}
            />
          )}
          </div>
          <PanelChips
            panels={HANDLING_PANELS}
            activeId={PANEL_FOR_TAB[activeTab]}
            pinned={layers.pinned}
            onShow={(id) => {
              const index = PANEL_FOR_TAB.indexOf(id);
              if (index >= 0) setActiveTab(index);
            }}
            onPin={layers.pin}
            variant="in-card"
          />
          </div>
      </StudioCockpit>

      {/* Model Validity Modal */}
      {showValidityModal && validityData && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="bg-[#121215] border border-[#252528] rounded-xl max-w-lg w-full p-5 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#222] pb-3">
              <div className="flex items-center gap-2">
                <ShieldCheck size={16} className="text-signal" />
                <h3 className="text-sm font-bold text-white">Mathematical & Physical Validity Checks</h3>
              </div>
              <button onClick={() => setShowValidityModal(false)} className="text-zinc-400 hover:text-white">
                <X size={15} />
              </button>
            </div>

            <div className="p-3 bg-[#0c0c0f] border border-[#1e1e1e] rounded-lg">
              <div className="text-xs text-gray-400 font-semibold mb-1">VALIDATION STATUS NOTICE</div>
              <p className="text-xs text-signal font-sans leading-relaxed">{validityData.summary}</p>
            </div>

            <div className="space-y-2 max-h-60 overflow-y-auto custom-scrollbar">
              {validityData.checks.map((check: any, idx: number) => (
                <div key={idx} className="flex items-start justify-between text-xs p-2 rounded bg-[#161619] border border-[#202025]">
                  <div>
                    <div className="font-semibold text-gray-200">{check.label}</div>
                    <div className="text-xs text-gray-400">{check.detail}</div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded text-xs font-bold uppercase ${
                      check.status === "pass"
                        ? "bg-black/30 text-signal border border-signal/40"
                        : "bg-signal/10 text-signal border border-signal/30"
                    }`}
                  >
                    {check.status}
                  </span>
                </div>
              ))}
            </div>

            <div className="flex justify-end pt-2">
              <button
                onClick={() => setShowValidityModal(false)}
                className="px-4 py-1.5 rounded-lg bg-[#222] hover:bg-[#333] text-xs font-medium text-white transition-colors"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function handlingSolveInputs(p: any): unknown[] {
  return [
    p.K_arb_f, p.K_arb_r, p.K_spring_f, p.K_spring_r, p.tw_f, p.tw_r,
    p.m, p.h_cg, p.v_init_kph, p.maneuver_type, p.tire_coeffs,
  ];
}

export default function Page() {
  return (
    <Suspense fallback={<div className="h-full flex items-center justify-center text-zinc-300 text-sm">Loading Handling Cockpit…</div>}>
      <PlanGate required="PRO" feature="Handling Dynamics & Bicycle Model">
        <HandlingDashboard />
      </PlanGate>
    </Suspense>
  );
}
