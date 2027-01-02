// Handling Page — Production Engineering Analysis Cockpit
"use client";

import { useState, Suspense, useRef, useEffect, useMemo } from "react";
import dynamic from "next/dynamic";
import {
  Play,
  Settings2,
  AlertTriangle,
  Info,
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
import { handlingHistoryParams } from "../../lib/v2/handlingHistory";
import PDFExport from "../../components/PDFExport";
import { handlingReport } from "../../lib/report/handling";
import { createRunGate, runHandlingAnalysis, type AssumptionNoticeLine } from "../../lib/handlingRun";
import { resetConfirmSentence } from "../../lib/handlingReset";
import SolveStatusStrip from "../../components/handling/SolveStatusStrip";
import { problemOf, type SolveStatus } from "../../lib/solveRefusal";
import { handlingSolverParams, handlingSetupB, massSweep, massSweepRange, UNSPRUNG_DEFAULT_KG_PER_AXLE } from "../../lib/handlingRequests";
import { ARB_RATE_UNIT, SPRING_RATE_UNIT } from "../../lib/units";
import { HANDLING_AERO_LABEL } from "../../lib/handlingAero";
import EnvelopePlot from "../../components/v2/instruments/EnvelopePlot";
import StudioCockpit from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import StudioCard from "../../components/studio/StudioCard";
import {
  BAR_STEP_LESSON,
  BAR_STEP_NM_PER_RAD,
  kusAtLimitHeroLabel,
  KUS_DASH_REASON,
  KUS_LIMIT_READING_G,
  KUS_MEAN_LABEL,
  KUS_TIRE_CAVEAT,
  barStepRows,
  kusAtG,
} from "../../lib/handlingBalance";
import PanelChips from "../../components/studio/PanelChips";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { HANDLING_INVENTORY, HANDLING_PANELS } from "./inventory";
import {
  createSolveBaseline,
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
import { useFieldProvenance } from "../../hooks/useFieldProvenance";
import {
  applyVehicleSeed,
  browserStorage,
  loadHandlingDraft,
  saveHandlingDraft,
  seedNotice,
  type HandlingDraft,
  type VehicleSeedField,
} from "../../lib/handlingDraft";
import ProvenanceBadge from "../../components/sim/ProvenanceBadge";
/** The handling inputs that carry a provenance badge. */
type HandlingNumberKey =
  | "v_init_kph" | "K_spring_f" | "K_spring_r" | "K_arb_f" | "K_arb_r"
  | "tw_f" | "tw_r" | "m" | "h_cg";

/**
 * Why an untouched handling input is labelled ASSUMED_DEFAULT: these are the
 * page's own generic-car starting values (1200 kg, 0.40 m CG, 1.6 m tracks,
 * 30 kN/m springs, 20/10 kNm/rad ARBs, 2.2 m^2 frontal area), not a measurement
 * of any particular car. The mass, CG height and both track widths stop being
 * assumptions as soon as a workspace vehicle fills them in.
 */
const HANDLING_DEFAULT_ORIGIN_REASON =
  "generic example car in app/handling/page.tsx (1200 kg, 0.40 m CG height, 1.6 m tracks, 30 kN/m springs, 20/10 kNm/rad ARBs). Not a measurement of your car.";

import { rollDistribution, rollDistributionReadout, rollStiffnessFront, rollStiffnessRear, trackUsedLabel, withTrack } from "../../lib/handlingRoll";
import { ROAD_WHEEL_STEER_SERIES_LABEL, ROAD_WHEEL_STEER_TITLE, cornerUtilisation, formatSignedDelta, formatUtilisation, steerAngleAxis } from "../../lib/handlingDisplay";
import { TIRE_STATE_AY_G, tireStateAtAy, tireStateRow, type TireStateRow } from "../../lib/tireStates";
import { SPRING_RATE_AXIS_TEXT } from "../../lib/springRateAxis";

import { arbRateLabel } from "../../lib/arbRateAxis";

/** The handling model forms axle roll stiffness as 0.5 * K_spring * track^2 + K_arb
 *  (physics/handling_model.py), so this page's bar is the roll-stiffness term in Nm/rad,
 *  not the wheel rate the setup diff and the sensitivity page quote. */
/** The two spring-rate rows. The words come from the shared axis constant so the page cannot
 *  drift from the other screens that print the same quantity. */
export const HANDLING_SPRING_F_LABEL = `Spring F (${SPRING_RATE_AXIS_TEXT.wheel})`;
export const HANDLING_SPRING_R_LABEL = `Spring R (${SPRING_RATE_AXIS_TEXT.wheel})`;

export const HANDLING_ARB_F_LABEL = arbRateLabel("roll", "F");
export const HANDLING_ARB_R_LABEL = arbRateLabel("roll", "R");
export const HANDLING_ARB_FRONT_INPUT_LABEL = arbRateLabel("roll", "front");
export const HANDLING_ARB_REAR_INPUT_LABEL = arbRateLabel("roll", "rear");

/** Where the four rates in the Roll Stiffness section come from, said on the page rather than left
 *  to the reader. Mass, CG height, track widths and unsprung mass are seeded from the workspace
 *  vehicle; the spring and bar rates are not, and cannot be as things stand: the setup carries
 *  spring rates at the seat, this page takes them at the wheel, and nothing in the workspace
 *  carries the motion ratio between the two. A rate that reads as though it came from the selected
 *  car and did not is the defect this sentence prevents. */
export const HANDLING_RATE_SOURCE_NOTE =
  "Page defaults, not taken from the selected vehicle: the workspace setup carries spring rates at the seat, this page takes them at the wheel, and nothing in the workspace carries the motion ratio between the two. The bar rates have no vehicle source either.";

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
  // The last solve's outcome, kept so a refusal stays on screen after the toast is gone.
  const [solveStatus, setSolveStatus] = useState<SolveStatus>({ state: "idle" });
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
  // The inputs have moved since the last solve. The results are behind them until the
  // customer presses Solve, and nothing is charged for the edit itself.
  const [unsolvedChanges, setUnsolvedChanges] = useState(false);
  const [scenarioData, setScenarioData] = useState<any | null>(null);
  const [comparisonData, setComparisonData] = useState<any | null>(null);
  const [barStepDiagram, setBarStepDiagram] = useState<any | null>(null);
  const [sweepData, setSweepData] = useState<any | null>(null);
  const [validityData, setValidityData] = useState<any | null>(null);
  const [provenanceData, setProvenanceData] = useState<any | null>(null);
  const [assumptionsWarnings, setAssumptionsWarnings] = useState<string[]>([]);
  // The server's structured assumption notices, one line each, beside the warnings above.
  const [assumptionNotices, setAssumptionNotices] = useState<AssumptionNoticeLine[]>([]);
  // What the page changed under the reader when it opened, and why. Shown in the panel above the
  // analysis, not in the toast that disappears before it is read.
  const [draftNotice, setDraftNotice] = useState<string | null>(null);
  // The fields the reader typed. Persisted with the values so a vehicle seed knows what to leave
  // alone, and so the next visit restores the same provenance.
  const [editedFields, setEditedFields] = useState<string[]>([]);
  // Where the unsprung mass on screen came from. Nothing else on the page can reveal it, and the
  // number decides the sprung mass the solver runs on.
  // Three states, because two of them used to read the same: a mass we assumed, and a mass a
  // vehicle supplied as one per-corner figure that the page then applied to both axles. The
  // second is an equal front/rear split, which is an assumption the page has to state.
  const [unsprungSource, setUnsprungSource] = useState<"assumed" | "vehicle" | "vehicle-split">(
    "assumed"
  );
  const [showValidityModal, setShowValidityModal] = useState(false);
  const [isCreatingQuestion, setIsCreatingQuestion] = useState(false);

  // Sensitivity sweep settings
  const [sweepParamName, setSweepParamName] = useState("roll_dist");

  // Primary active vehicle parameters with undo/redo
  // Reset replaces the car. It asks first, because it is the only control on this page that
  // destroys what the user loaded and there is no undo for it.
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);
  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo({
    maneuver_type: "step_steer",
    v_init_kph: 100.0,
    m: 1200.0,
    // Per axle, both corners together, which is the basis the handling model uses.
    m_uf: UNSPRUNG_DEFAULT_KG_PER_AXLE,
    m_ur: UNSPRUNG_DEFAULT_KG_PER_AXLE,
    h_cg: 0.40,
    roll_dist: 0.55,
    K_spring_f: 30000.0,
    K_spring_r: 30000.0,
    K_arb_f: 20000.0,
    K_arb_r: 10000.0,
    tw_f: 1.6,
    tw_r: 1.6,
    C_l: 1.65,
    C_d: 0.30,
    frontal_area: 2.2,
    tire_coeffs: null as Record<string, number> | null,
  });

  // Where each editable number came from. The page's own note already says the
  // car is generic; this puts that statement on each number, and stops saying it
  // for the four fields a workspace vehicle fills in.
  const fieldOrigin = useFieldProvenance(HANDLING_DEFAULT_ORIGIN_REASON);
  const paramProps = (key: HandlingNumberKey) => ({
    provenance: fieldOrigin.origin(key).kind,
    provenanceReason: fieldOrigin.origin(key).reason,
    onChange: (v: number) => {
      fieldOrigin.markEdited(key);
      setEditedFields((prev) => (prev.includes(key) ? prev : [...prev, key]));
      setParams((prev: any) => ({ ...prev, [key]: v }));
    },
  });

  const showToast = (msg: string, type: Toast["type"]) => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3500);
  };

  // Seed mass/CoG/track from the shared Workspace vehicle when it changes, so
  // handling analysis never runs against a split-brain hardcoded car - and restore what the reader
  // typed last time, which used to be lost on every reload.
  const { vehicle: workspaceVehicle, activeVehicleContext, setVehicle } = useWorkspace();
  const handlingSeededFor = useRef<string | null>(null);
  // A separate "has run at all" flag: the vehicle id alone cannot say, because "no vehicle" is also
  // a value it can hold, and React invokes mount effects twice in development. Without this the
  // second invocation re-derived the starting values from the live state and put the defaults back
  // over the draft it had just restored.
  const handlingSeededOnce = useRef(false);
  const handlingBaseline = useRef(createSolveBaseline());
  // The draft is read once, on the first run of the effect below: reading it on every vehicle change
  // would put a stale copy back over values the reader has typed since.
  const handlingDraftRef = useRef<HandlingDraft | null | undefined>(undefined);
  useEffect(() => {
    const vehicleId = workspaceVehicle?.id ?? null;
    if (handlingSeededOnce.current && handlingSeededFor.current === vehicleId) return;
    const firstSeed = !handlingSeededOnce.current;
    handlingSeededOnce.current = true;
    handlingSeededFor.current = vehicleId;
    if (handlingDraftRef.current === undefined) {
      handlingDraftRef.current = loadHandlingDraft(browserStorage());
    }
    const draft = handlingDraftRef.current;
    const restored = Boolean(firstSeed && draft);
    // What the page starts this pass from: the live values, with the reader's last visit merged in
    // on the first pass only.
    let working: Record<string, unknown> = { ...params };
    if (restored && draft) working = { ...working, ...draft.params };
    const edited = new Set<string>([...editedFields, ...(restored && draft ? draft.edited : [])]);
    if (restored && draft) {
      for (const key of draft.edited) {
        if (key in working) fieldOrigin.markEdited(key);
      }
    }

    if (workspaceVehicle) {
      const vehicleName = workspaceVehicle.name ?? workspaceVehicle.id;
      // Only the fields the vehicle actually carries can be seeded. A vehicle with no mass on it
      // leaves the stated default in place, and that default is not the user's number.
      const fields: VehicleSeedField[] = [];
      const add = (key: string, label: string, unit: string, value: unknown) => {
        if (typeof value === "number" && Number.isFinite(value)) fields.push({ key, label, unit, value });
      };
      add("m", "mass", "kg", workspaceVehicle.mass_kg);
      add("h_cg", "CG height", "m", workspaceVehicle.cg_height_m);
      add("tw_f", "front track", "m", workspaceVehicle.track_width_m);
      add("tw_r", "rear track", "m", workspaceVehicle.track_width_m);
      const seed = applyVehicleSeed(working, [...edited], fields);
      working = seed.params;
      // A field the vehicle set becomes the user's own number, with the record it came from; a field
      // the reader typed keeps that provenance, because the page did not replace it.
      for (const change of seed.changed) {
        fieldOrigin.markFromUserRecord(change.key, `taken from your vehicle "${vehicleName}" in the workspace`);
      }
      setDraftNotice(seedNotice(vehicleName, seed, restored));
      // Unsprung mass is stored per corner on a vehicle and the handling model takes it per axle,
      // so a vehicle's figure doubles on the way in. A vehicle that carries none leaves the stated
      // default in place, and the notice above the panels says which of the two is in use.
      const vehicleUnsprung = workspaceVehicle.unsprung_mass_kg;
      if (typeof vehicleUnsprung === "number" && vehicleUnsprung > 0) {
        setUnsprungSource("vehicle-split");
        working = { ...working, m_uf: 2 * vehicleUnsprung, m_ur: 2 * vehicleUnsprung };
      }
      if (firstSeed) {
        handlingBaseline.current.set(solveInputKey(handlingSolveInputs(working)));
      }
    } else if (restored) {
      setDraftNotice("Your values from your last visit on this browser were restored.");
    }

    setEditedFields([...edited]);
    setParams((p: any) => ({ ...p, ...working }));
    // Runs when the workspace vehicle changes, not when a value changes: a value change is the
    // reader's edit, and re-seeding on it would undo the edit it was reacting to.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceVehicle]);

  // Every change is written to this browser's storage, so a reload or a trip to another page and
  // back finds the values where the reader left them. localStorage rather than a saved draft on the
  // account: that would survive a different machine, but it needs a save control and a write
  // endpoint before it is worth anything, and this is the smallest thing that makes a typed value
  // survive a reload.
  useEffect(() => {
    if (handlingDraftRef.current === undefined) return; // nothing has been read or typed yet
    saveHandlingDraft(browserStorage(), params, editedFields);
  }, [params, editedFields]);

  // Live front roll stiffness distribution derived from front/rear springs, track widths & ARBs
  // The status bar names one vehicle for the workspace; this page runs its own
  // handling parameter set, so the header names the car this studio actually runs.
  const { setPageVehicle } = useWorkspace();
  const pageVehicleLabel = useMemo(
    () =>
      handlingVehicleLabel({
        m: params.m,
        h_cg: params.h_cg,
        tw_f: params.tw_f,
        // The workspace vehicle carries its own provenance in its name - "(not measured)" on the
        // seeded baseline - so the strip can say what the notice below it already says.
        vehicleName: workspaceVehicle?.name,
      }),
    [params.m, params.h_cg, params.tw_f, workspaceVehicle?.name],
  );
  useEffect(() => {
    setPageVehicle(pageVehicleLabel);
    return () => setPageVehicle(null);
  }, [setPageVehicle, pageVehicleLabel]);

  const kRollFront = rollStiffnessFront(params);
  const kRollRear = rollStiffnessRear(params);
  const computedRollDist = rollDistribution(params);
  const rollDistReadout = rollDistributionReadout(params);
  const trackUsed = trackUsedLabel(params);

  // Unsprung mass is the one number on this page that no workspace vehicle has supplied yet, so the
  // page names the value it used and where it came from, beside the server's own assumption notices.
  const unsprungNotice =
    unsprungSource === "assumed"
      ? `Unsprung mass assumed: ${params.m_uf.toFixed(1)} kg front and ${params.m_ur.toFixed(1)} kg rear, per axle (both corners together). No workspace vehicle carries an unsprung mass, so this is the stated default, not a measurement.`
      : unsprungSource === "vehicle-split"
        ? `Unsprung mass from the workspace vehicle: ${params.m_uf.toFixed(1)} kg front and ${params.m_ur.toFixed(1)} kg rear, per axle. The vehicle carries one figure per corner and this page needs one per axle, so that figure is doubled and used at both ends - the front/rear unsprung mass is split equally between the axles, which is an assumption, not something the vehicle records. It moves the static front weight fraction toward 50/50: on a 1200 kg car, shifting 17 kg of the 80 kg unsprung total to the front is worth about 1.5 points of front weight. Front and rear axle weights from scales settle the split and replace this notice with a measured one.`
        : `Unsprung mass from the workspace vehicle: ${params.m_uf.toFixed(1)} kg front and ${params.m_ur.toFixed(1)} kg rear, per axle. It is saved with the vehicle, so it is a saved figure rather than a measurement.`;
  const shownAssumptions = [unsprungNotice, ...assumptionsWarnings];

  // Spend a run on mount only where the page policy allows it. Handling does
  // not: the workspace vehicle is seeded a tick after mount, so a mount run is
  // paid on the default car and superseded immediately. "Solve Handling" or the
  // first parameter change starts the analysis instead.
  useEffect(() => {
    if (!solveOnMount("handling")) return;
    runFullAnalysis();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // A parameter change does not spend a run. This page used to re-solve on a 300 ms
  // debounce after every edit, which charged the trial for the app's own decision to
  // recompute while someone was still typing. The results now say they are behind the
  // inputs and wait for "Solve Handling".
  const handlingMountedRef = useRef(false);
  useEffect(() => {
    const inputKey = solveInputKey(handlingSolveInputs(params));
    if (!handlingMountedRef.current) {
      handlingMountedRef.current = true;
      if (!handlingBaseline.current.has()) handlingBaseline.current.set(inputKey);
      return;
    }
    if (!handlingBaseline.current.shouldSolve(inputKey)) return;
    setUnsolvedChanges(true);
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
  // The run the last solve was charged to. The bar-step card and the sweep are part of
  // the action that opened it, so they ride it instead of opening (and paying for) a run
  // of their own.
  const runIdRef = useRef<string | null>(null);
  const runFullAnalysis = () => {
    // The strip describes the attempt in front of the reader: it is cleared of the last outcome and
    // shows the solve from the press, so a refusal that comes back in 211 ms still leaves a visible
    // trace of the press that caused it.
    setSolveStatus({ state: "solving" });
    return runHandlingAnalysis({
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
        // The run id comes from the diagram call above. Without it here the server opens
        // a second run for the same press and charges for it, which is the defect this
        // page exists to prove fixed.
        scenario: (p, runId) =>
          HandlingApi.runHandlingScenario({
            params: handlingSolverParams(p),
            scenario_type: p.maneuver_type,
            v_kph: p.v_init_kph,
            steer_amplitude_deg: HANDLING_STEER_DEG,
            duration_s: HANDLING_DURATION_S,
            runId,
          }),
        compare: (p, runId) =>
          HandlingApi.compareHandlingSetups({
            setup_a: handlingSolverParams(p),
            setup_b: handlingSetupB(p),
            name_a: "Setup A (Active)",
            name_b: "Setup B (Stiffer Front ARB)",
            speed_kph: p.v_init_kph,
            runId,
          }),
      },
      set: {
        running: setIsRunning,
        diagram: setDiagramData,
        validity: setValidityData,
        provenance: setProvenanceData,
        warnings: setAssumptionsWarnings,
        notices: setAssumptionNotices,
        scenario: setScenarioData,
        comparison: setComparisonData,
      },
      onRunId: (runId) => {
        runIdRef.current = runId;
      },
      onSolved: (diagRes) => {
        saveSimulationToHistory("sl_sim_history_handling", { ...params, roll_dist: computedRollDist }, diagRes.diagram);
        setUnsolvedChanges(false);
        setSolveStatus({ state: "solved" });
        handlingBaseline.current.set(solveInputKey(handlingSolveInputs(params)));
        showToast("Handling analysis solved successfully", "success");
      },
      // The sentence, never the transport: a spent trial answers 403 with a detail document, and the
      // page used to print that document cut mid-word.
      onError: (err) => {
        // The banner is the one voice: a toast that fades in 3.5 s left the previous run's numbers
        // on screen with nothing beside them, which is how a refusal came to read as a dead button.
        setSolveStatus({ state: "refused", problem: problemOf(err, "Failed to solve handling dynamics") });
      },
    });
  };

  // The same car with only the front bar stepped, solved after each analysis so the card below
  // can show what the bar does outside the 0.08-0.35 G mean the headline reports.
  useEffect(() => {
    if (!diagramData) return;
    let live = true;
    setBarStepDiagram(null);
    HandlingApi.getHandlingDiagram({
      params: handlingSolverParams({ ...params, K_arb_f: params.K_arb_f + BAR_STEP_NM_PER_RAD, roll_dist: undefined }),
      speed_kph: params.v_init_kph,
      max_ay_g: HANDLING_MAX_AY_G,
      setup_id: HANDLING_SETUP_ID,
      runId: runIdRef.current,
    })
      .then((r: any) => { if (live) setBarStepDiagram(r.diagram); })
      .catch(() => { if (live) setBarStepDiagram(null); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [diagramData]);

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
          (pp, runId) => HandlingApi.getHandlingDiagram({ params: pp, speed_kph: params.v_init_kph, max_ay_g: HANDLING_MAX_AY_G, setup_id: HANDLING_SETUP_ID, runId }),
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
      const finding = `Stiffer front roll stiffness shifted Kus by ${formatSignedDelta(comparisonData.metrics_summary.delta_kus, "deg/g")}, increasing understeer.`;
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
  const kusAtLimit = kusAtG(diagramData?.points, KUS_LIMIT_READING_G);
  const peakAy = diagramData?.ay_peak_g ?? 0.0;
  const yawTau = scenarioData?.metrics?.yaw_time_constant_ms ?? 0.0;
  const limitingAxle = diagramData?.limiting_axle ?? "BALANCED";

  // Operating tire point (apex midpoint)
  // The row at the lateral acceleration this panel is labelled with, not a fraction of however
  // many rows the sweep returned. lib/tireStates.ts owns the rule.
  const tireState = useMemo(
    () => tireStateAtAy(diagramData?.points as TireStateRow[] | undefined),
    [diagramData],
  );
  const tireRow = tireStateRow(tireState);

  // Per-wheel utilization exactly as the solver reported it. The panel used to multiply the
  // axle figure by 0.75/1.15/0.78/1.08 to make four wheels look plausible; nothing does now.
  const cornerUtil = useMemo(() => cornerUtilisation(tireRow), [tireRow]);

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

      <SolveStatusStrip
        status={solveStatus}
        hasResults={Boolean(diagramData)}
        runId={provenanceData?.handling_run_id}
      />

      {!isRunning && !diagramData && (
        <div
          role="status"
          data-testid="unsolved-changes-note"
          className="mb-3 rounded-xl border border-slate-500/20 bg-slate-500/5 p-3 text-sm text-slate-100/90"
        >
          Nothing has been solved on this page yet. Press Solve Handling to run the analysis for this car.
        </div>
      )}

      {unsolvedChanges && !isRunning && diagramData && (
        <div
          role="status"
          data-testid="unsolved-changes-note"
          className="mb-3 rounded-xl border border-slate-500/20 bg-slate-500/5 p-3 text-sm text-slate-100/90"
        >
          These results were solved for the previous parameters. Press Solve Handling to update them.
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
          { id: "handling.number.understeer_gradient", label: KUS_MEAN_LABEL, value: noDiagram ? "\u2014" : kusLinear.toFixed(2), unit: "deg/G" },
          { id: "handling.number.peak_lat_g", label: "Peak lateral grip", value: noDiagram ? "\u2014" : peakAy.toFixed(2), unit: "G" },
          { id: "handling.number.yaw_time_constant", label: "Yaw time constant", value: noScenario ? "\u2014" : yawTau.toFixed(0), unit: "ms" },
          { id: "handling.number.limiting_axle", label: "Limiting axle", value: noDiagram ? "\u2014" : limitingAxle },
        ]}
        primaryAction={{ label: "Solve Handling", onClick: () => runFullAnalysis(), loading: isRunning, disabled: isRunning }}
        onUndo={canUndo ? undo : undefined}
        onRedo={canRedo ? redo : undefined}
        onReset={() => setResetConfirmOpen(true)}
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
              renderParams={handlingHistoryParams}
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
                  warnings: assumptionsWarnings,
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
                });
              }}
            />
          </>
        }
        leftCards={
          <>
            <VerdictRail
              status={isRunning ? "UNVERIFIED" : verdict.status}
              statusLabel={verdictText}
              heroes={[
                { label: KUS_MEAN_LABEL, value: isRunning ? null : diagramData?.kus_linear_deg_per_g, unit: "deg/G", decimals: 2 },
                { label: kusAtLimitHeroLabel(Boolean(diagramData), assumptionsWarnings), value: isRunning ? null : kusAtG(diagramData?.points, KUS_LIMIT_READING_G), unit: "deg/G", decimals: 2 },
                { label: "Peak lateral grip", value: isRunning ? null : diagramData?.ay_peak_g, unit: "G", decimals: 2 },
                { label: "Limiting axle", value: isRunning ? null : diagramData?.limiting_axle },
              ]}
              solverVersion={provenanceData?.solver_versions?.handling_dynamics}
            />
            <StudioCard title="Front bar step" testId="handling-bar-step">
              {!diagramData || !barStepDiagram ? (
                <div className="text-xs text-gray-400">{diagramData ? "Solving the stepped setup..." : "Solve to compare."}</div>
              ) : (
                <div className="text-xs">
                  <div className="mb-1 text-gray-400">
                    Front ARB {params.K_arb_f.toFixed(0)} to {(params.K_arb_f + BAR_STEP_NM_PER_RAD).toFixed(0)} Nm/rad (+{BAR_STEP_NM_PER_RAD} step), nothing else changed
                  </div>
                  <table className="w-full font-mono">
                    <thead>
                      <tr className="text-gray-500">
                        <th className="text-left font-normal"></th>
                        <th className="pl-3 text-right font-normal">{params.K_arb_f.toFixed(0)}</th>
                        <th className="pl-3 text-right font-normal">{(params.K_arb_f + BAR_STEP_NM_PER_RAD).toFixed(0)}</th>
                        <th className="pl-3 text-right font-normal">change</th>
                      </tr>
                    </thead>
                    <tbody>
                      {barStepRows(diagramData, barStepDiagram).map((r) => (
                        <tr key={r.key} data-testid={`bar-step-${r.key}`}>
                          <td className="py-0.5 pr-2 text-left font-sans text-gray-300">{r.label}</td>
                          <td className="pl-3 text-right text-gray-100" title={r.before == null ? KUS_DASH_REASON : undefined}>{r.before == null ? "\u2014" : r.before.toFixed(r.decimals)}</td>
                          <td className="pl-3 text-right text-gray-100" title={r.after == null ? KUS_DASH_REASON : undefined}>{r.after == null ? "\u2014" : r.after.toFixed(r.decimals)}</td>
                          <td className="pl-3 text-right text-signal">{r.change == null ? "\u2014" : `${r.change >= 0 ? "+" : ""}${r.change.toFixed(r.decimals)}`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className="mt-1.5 text-gray-400">{BAR_STEP_LESSON}</div>
                  <div className="mt-1 text-gray-500">{KUS_TIRE_CAVEAT}</div>
                  {barStepRows(diagramData, barStepDiagram).some((r) => r.key === "kus_limit" && (r.before == null || r.after == null)) && (
                    <div className="mt-1 text-gray-500">{KUS_DASH_REASON}</div>
                  )}
                </div>
              )}
            </StudioCard>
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
            { label: "Unsprung mass F", value: params.m_uf.toFixed(1), unit: "kg/axle" },
            { label: "Unsprung mass R", value: params.m_ur.toFixed(1), unit: "kg/axle" },
            { label: HANDLING_SPRING_F_LABEL, value: params.K_spring_f.toFixed(0), unit: SPRING_RATE_UNIT },
            { label: HANDLING_SPRING_R_LABEL, value: params.K_spring_r.toFixed(0), unit: SPRING_RATE_UNIT },
            { label: HANDLING_ARB_F_LABEL, value: params.K_arb_f.toFixed(0), unit: ARB_RATE_UNIT },
            { label: HANDLING_ARB_R_LABEL, value: params.K_arb_r.toFixed(0), unit: ARB_RATE_UNIT },
            { label: rollDistReadout.computed.label, value: rollDistReadout.computed.value, unit: "%" },
            { label: HANDLING_AERO_LABEL, value: params.C_l.toFixed(2), unit: "" },
            { label: "Drag coefficient Cd", value: params.C_d.toFixed(2), unit: "" },
            { label: "Frontal area", value: params.frontal_area.toFixed(1), unit: "m2" },
            { label: "Roll stiffness F", value: withTrack(kRollFront, params.tw_f), unit: "" },
            { label: "Roll stiffness R", value: withTrack(kRollRear, params.tw_r), unit: "" },
            { label: rollDistReadout.input.label, value: rollDistReadout.input.value, unit: "%", note: rollDistReadout.input.note },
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
            <p className="text-xs text-zinc-400" data-testid="handling-inputs-provenance">
              Assumed vehicle. These parameters start from a generic car and are replaced when a workspace vehicle is
              loaded; anything not taken from your own car is an assumption, not a measurement. Each number below carries
the badge for where its current value came from. &quot;Roll
              distribution&quot; is computed from the spring and ARB rates below and only falls back to the 0.55 input
              when both roll stiffnesses are zero. Unsprung mass is per axle, both corners together, and the notice
              above the panels names the value in use and where it came from.
            </p>
            <ParamSection title="Test Conditions">
              <ParameterInput
                label="Vehicle Speed"
                val={params.v_init_kph}
                unit="km/h"
                step={5.0}
                {...paramProps("v_init_kph")}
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
              <p className="text-xs text-zinc-400" data-testid="handling-rate-source-note">
                {HANDLING_RATE_SOURCE_NOTE}
              </p>
              <div className="bg-[#0d0d0f] border border-[#252525] rounded-lg px-2.5 py-2 flex items-center justify-between">
                <div>
                  <div className="text-xs text-gray-300 font-medium">
                    Front Roll Stiffness %
                    <ProvenanceBadge
                      provenance="DERIVED"
                      reason="computed here from the spring and ARB rates below, not measured on a car"
                      testId="provenance-roll-distribution"
                      className="ml-1.5"
                    />
                  </div>
                  <div className="text-xs text-zinc-400">Live from springs + ARBs</div>
                  <div className="text-xs text-zinc-400 font-mono">{trackUsed}</div>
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
                label="Front Spring Rate (at the wheel)"
                val={params.K_spring_f}
                unit="N/m"
                step={1000.0}
                min={1000.0}
                {...paramProps("K_spring_f")}
              />
              <ParameterInput
                label="Rear Spring Rate (at the wheel)"
                val={params.K_spring_r}
                unit="N/m"
                step={1000.0}
                min={1000.0}
                {...paramProps("K_spring_r")}
              />
              <ParameterInput
                label={HANDLING_ARB_FRONT_INPUT_LABEL}
                hint="Nm/rad (roll moment, not wheel rate)"
                hintTitle="Roll moment per radian, Nm/rad: this is already a roll stiffness, not a rate measured at the wheel."
                val={params.K_arb_f}
                unit={ARB_RATE_UNIT}
                step={1000.0}
                min={0}
                {...paramProps("K_arb_f")}
              />
              <ParameterInput
                label={HANDLING_ARB_REAR_INPUT_LABEL}
                hint="Nm/rad (roll moment, not wheel rate)"
                hintTitle="Roll moment per radian, Nm/rad: this is already a roll stiffness, not a rate measured at the wheel."
                val={params.K_arb_r}
                unit={ARB_RATE_UNIT}
                step={1000.0}
                min={0}
                {...paramProps("K_arb_r")}
              />
            </ParamSection>

            <ParamSection title="Track Width">
              <p className="text-xs text-zinc-400">
                Roll stiffness above is half the spring rate times this track squared, so these two numbers move every
                figure derived from roll stiffness and every load transfer the solver returns. They start from the
                workspace vehicle when one is loaded and are yours to change here.
              </p>
              <ParameterInput
                label="Track Width Front"
                val={params.tw_f}
                unit="m"
                step={0.01}
                min={1.0}
                {...paramProps("tw_f")}
              />
              <ParameterInput
                label="Track Width Rear"
                val={params.tw_r}
                unit="m"
                step={0.01}
                min={1.0}
                {...paramProps("tw_r")}
              />
            </ParamSection>

            <ParamSection title="Mass & Center of Gravity">
              <ParameterInput
                label="Total Vehicle Mass"
                val={params.m}
                unit="kg"
                step={25.0}
                {...paramProps("m")}
              />
              <ParameterInput
                label="CG Height (Sprung)"
                val={params.h_cg}
                unit="m"
                step={0.02}
                {...paramProps("h_cg")}
              />
              <ParameterInput
                label="Unsprung Mass F"
                hint="kg per axle (both corners)"
                hintTitle="The handling model takes unsprung mass per axle, so this is both front corners together, not one corner."
                val={params.m_uf}
                unit="kg/axle"
                step={5.0}
                min={0.0}
                onChange={(v) => {
                  // Saved with the workspace vehicle, so the figure survives a reload and the notice
                  // above the panels names it as a saved value rather than a measurement.
                  setUnsprungSource("vehicle");
                  setParams({ ...params, m_uf: v });
                  setVehicle({ unsprung_mass_kg: v / 2 });
                }}
              />
              <ParameterInput
                label="Unsprung Mass R"
                hint="kg per axle (both corners)"
                hintTitle="The handling model takes unsprung mass per axle, so this is both rear corners together, not one corner."
                val={params.m_ur}
                unit="kg/axle"
                step={5.0}
                min={0.0}
                onChange={(v) => {
                  setUnsprungSource("vehicle");
                  setParams({ ...params, m_ur: v });
                  setVehicle({ unsprung_mass_kg: v / 2 });
                }}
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
      {resetConfirmOpen && (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 px-4"
          onClick={() => setResetConfirmOpen(false)}
        >
          <div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="handling-reset-title"
            data-testid="handling-reset-confirm"
            className="w-full max-w-md rounded-xl border border-[#252525] bg-[#0d0d0f] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="handling-reset-title" className="text-sm font-semibold text-white">Reset the car?</h2>
            <p data-testid="handling-reset-sentence" className="mt-2 text-xs leading-relaxed text-zinc-300">
              {resetConfirmSentence(params.m, params.h_cg)}
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setResetConfirmOpen(false)}
                className="rounded-lg border border-[#2a2a2e] bg-[#161618] px-3 py-1.5 text-xs text-gray-300 hover:text-white"
              >
                Keep my car
              </button>
              <button
                type="button"
                data-testid="handling-reset-apply"
                onClick={() => { reset(); setResetConfirmOpen(false); }}
                className="rounded-lg border border-signal bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:bg-[#d6f56e]"
              >
                Reset to the generic example
              </button>
            </div>
          </div>
        </div>
      )}
          {/* The export target. PDF export captures this node, so it wraps everything on screen. */}
          <div id="sim-report" className="flex flex-1 flex-col gap-3 min-w-0">
          {draftNotice && (
            <div
              data-testid="handling-kept-values"
              role="status"
              className="shrink-0 rounded border border-hairline bg-panel px-3 py-2 text-xs text-gray-200 flex items-start gap-2"
            >
              <Info size={14} className="text-signal shrink-0 mt-0.5" />
              <span>{draftNotice}</span>
            </div>
          )}

          {shownAssumptions.length > 0 && (
            <div data-testid="handling-assumptions-warning" role="status" className="shrink-0 rounded border border-signal/40 bg-panel px-3 py-2 text-xs text-gray-200 flex items-start gap-2">
              <AlertTriangle size={14} className="text-signal shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <span className="font-semibold text-signal">Assumption Notice: </span>
                <span>{shownAssumptions.join(" • ")}</span>
                {assumptionNotices.map((n, i) => (
                  <p key={i} data-testid="handling-assumption-notice">
                    {n.figure && (
                      <span className="mr-1.5 rounded bg-signal/10 px-1 font-mono text-xs leading-4 text-signal">{n.figure}</span>
                    )}
                    {n.message}
                  </p>
                ))}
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
                      yaxis: steerAngleAxis(DARK_BASE.yaxis),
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
              <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[minmax(360px,auto)] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                {/* 4-Wheel Schematic Display */}
                <div className="bg-[#121215] p-5 flex flex-col gap-3">
                  {/* Both halves of this header used to be free to overflow into each other:
                      the title ran under the tire-model label at 1280. The title wraps, the
                      label keeps its width, and the row is a two-line block when it needs to be. */}
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 pb-2 border-b border-[#222]">
                    <span className="text-xs font-bold text-gray-200 uppercase tracking-wider flex items-center gap-2 min-w-0 leading-tight">
                      <Car size={14} className="text-signal shrink-0" /> 4-Corner Tire States (Operating Point @ {TIRE_STATE_AY_G.toFixed(2)}G Ay)
                    </span>
                    <span className="text-xs text-signal font-mono shrink-0 whitespace-nowrap">Pacejka MF 5.2 Combined Slip</span>
                  </div>

                  {tireRow && (
                    <div className="grid grid-cols-2 gap-4">
                      {/* Front Left */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Front Left (Inner)</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{tireRow.Fz_fl} N</span></div>
                          <div>Slip α: <span className="text-white">{tireRow.alpha_f_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{formatUtilisation(cornerUtil.fl)} μ</span></div>
                        </div>
                      </div>

                      {/* Front Right */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Front Right (Outer)</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{tireRow.Fz_fr} N</span></div>
                          <div>Slip α: <span className="text-white">{tireRow.alpha_f_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{formatUtilisation(cornerUtil.fr)} μ</span></div>
                        </div>
                      </div>

                      {/* Rear Left */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Rear Left (Inner)</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{tireRow.Fz_rl} N</span></div>
                          <div>Slip α: <span className="text-white">{tireRow.alpha_r_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{formatUtilisation(cornerUtil.rl)} μ</span></div>
                        </div>
                      </div>

                      {/* Rear Right */}
                      <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-lg">
                        <div className="flex justify-between text-xs font-bold text-gray-300 mb-1">
                          <span>Rear Right (Outer)</span>
                        </div>
                        <div className="text-xs text-gray-400 space-y-0.5 font-mono">
                          <div>Fz: <span className="text-white">{tireRow.Fz_rr} N</span></div>
                          <div>Slip α: <span className="text-white">{tireRow.alpha_r_deg}°</span></div>
                          <div>Utilization: <span className="text-signal">{formatUtilisation(cornerUtil.rr)} μ</span></div>
                        </div>
                      </div>
                    </div>
                  )}

                  {tireState?.kind === "interpolated" && (
                    <div className="text-xs text-slate-200/90">
                      No solved row at {TIRE_STATE_AY_G.toFixed(2)} g. These values are interpolated between the
                      solved rows at {tireState.below_g.toFixed(3)} g and {tireState.above_g.toFixed(3)} g, so they are
                      derived, not solved.
                    </div>
                  )}
                  {tireState?.kind === "unreachable" && (
                    <div className="text-xs text-slate-200/90">
                      This sweep does not reach {TIRE_STATE_AY_G.toFixed(2)} g (rows run {tireState.min_g.toFixed(3)} to{" "}
                      {tireState.max_g.toFixed(3)} g), so there is no tire state to show at this operating point.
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
                        name: ROAD_WHEEL_STEER_SERIES_LABEL,
                        line: { color: "#C8F04B", width: 1.5, dash: "dash" },
                      },
                    ]}
                    layout={handlingLayout({
                      title: { x: 0, xanchor: "left", text: ROAD_WHEEL_STEER_TITLE, font: { color: "#ddd", size: 12 } },
                      xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#777", size: 10 } } },
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Yaw Rate (°/s, + left) / Steer (°, + left)", font: { color: "#777", size: 10 } } },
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
                      yaxis: { ...DARK_BASE.yaxis, title: { text: "Ay (G, + left) / Sideslip (°)", font: { color: "#777", size: 10 } } },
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
                        yaxis: steerAngleAxis(DARK_BASE.yaxis),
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
                      Confidence: <strong className="text-signal">{comparisonData.confidence.score_pct == null ? "not scored" : `${comparisonData.confidence.score_pct}%`}</strong> ({comparisonData.confidence.rating})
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
              <p className="mt-1.5 text-xs text-gray-400 font-sans leading-relaxed">{KUS_TIRE_CAVEAT}</p>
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
