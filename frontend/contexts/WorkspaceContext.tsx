"use client";

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { ReportsApi } from "../lib/api_client";
import { runCheckFailure } from "../lib/heldRun";
import { useAuth } from "./AuthContext";

export interface VehicleState {
  id: string;
  name: string;
  version: string;
  mass_kg: number;
  wheelbase_m: number;
  track_width_m: number;
  cg_height_m: number;
  /** Unsprung mass per corner (kg), when the vehicle carries one. The handling model takes it per
   *  axle, so a page using it doubles it. */
  unsprung_mass_kg?: number;
  // Per corner, per axle. A record carrying both of these describes its own front/rear unsprung
  // split; a record carrying only unsprung_mass_kg does not, and a page that needs the split has
  // to say it assumed an equal one.
  unsprung_mass_front_corner_kg?: number;
  unsprung_mass_rear_corner_kg?: number;
}

export interface SetupState {
  id: string;
  name: string;
  version: string;
  k_spring_front: number;
  k_spring_rear: number;
  c_damper_front: number;
  c_damper_rear: number;
  k_arb_front: number;
  k_arb_rear: number;
  ride_height_front_mm: number;
  ride_height_rear_mm: number;
  camber_front_deg: number;
  toe_front_deg: number;
}

export interface TrackState {
  id: string;
  name: string;
  length_m: number;
  grip_multiplier: number;
  weather: "DRY" | "DAMP" | "WET";
  track_temp_c: number;
}

export interface TireState {
  id: string;
  name: string;
  model_type: "MF5.2" | "PACEJKA_2002" | "LINEAR";
  nominal_pressure_kpa: number;
  front_pressure_kpa: number;
  rear_pressure_kpa: number;
}

export interface TelemetryWorkspaceState {
  sessionId: string;
  datasetName: string | null;
  sampleRateHz: number;
  isStreaming: boolean;
  isReplaying: boolean;
  channelsCount: number;
  status: "IDLE" | "RECORDING" | "REPLAYING" | "STREAMING" | "DEGRADED";
}

export interface SimulationSolverInfo {
  solver: string;
  version: string;
  backend: string;
  build: string;
}

export interface SimulationWorkspaceState {
  activeRunId: string | null;
  jobId: string | null;
  simulationType: "quarter_car" | "half_car" | "full_car" | "lap_sim" | "active";
  status: "IDLE" | "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
  progress: number;
  startedAt: string | null;
  completedAt: string | null;
  solverInfo: SimulationSolverInfo;
  lastResult: any | null;
  error: any | null;
}

export interface OptimizationWorkspaceState {
  optimizationId: string | null;
  status: "IDLE" | "QUEUED" | "RUNNING" | "CONVERGED" | "FAILED";
  objective: "COMFORT" | "HANDLING" | "BALANCED";
  targetLapTimeDelta_s: number | null;
  results: any | null;
}

export interface ValidationCheckItem {
  label: string;
  /** "not_run" means nothing in this workspace evaluates the check; it is not a pass. */
  status: "pass" | "warn" | "fail" | "not_run";
  detail: string;
}

export interface ValidationWorkspaceState {
  status: "VALIDATED" | "CONDITIONAL" | "EXPERIMENTAL" | "OUT-OF-DOMAIN" | "SIMULATION ONLY (UNCORRELATED)" | "SIMULATION ONLY";
  score: number;
  correlation_pct: number;
  checks: ValidationCheckItem[];
  explanation: string;
}

export type WorkspaceMode = "PRODUCTION" | "DEMO";

export interface ActiveVehicleContext {
  vehicle: string;
  vehicleVersion: string;
  setup: string;
  setupVersion: string;
  track: string;
  session: string;
  modelVersion: string;
  telemetrySession: string;
}

/**
 * A vehicle the current page runs that is not the workspace selection, so the
 * header can name the car the page is actually solving with.
 */
export interface PageVehicle {
  name: string;
  version: string;
  note: string;
}

export interface WorkspaceContextType {
  mode: WorkspaceMode;
  pageVehicle: PageVehicle | null;
  setPageVehicle: (v: PageVehicle | null) => void;
  setMode: (mode: WorkspaceMode) => void;
  vehicle: VehicleState;
  setVehicle: (update: Partial<VehicleState>) => void;
  setup: SetupState;
  setSetup: (update: Partial<SetupState>) => void;
  track: TrackState;
  setTrack: (update: Partial<TrackState>) => void;
  tire: TireState;
  setTire: (update: Partial<TireState>) => void;
  telemetry: TelemetryWorkspaceState;
  setTelemetry: (update: Partial<TelemetryWorkspaceState>) => void;
  simulation: SimulationWorkspaceState;
  setSimulation: (update: Partial<SimulationWorkspaceState>) => void;
  optimization: OptimizationWorkspaceState;
  setOptimization: (update: Partial<OptimizationWorkspaceState>) => void;
  validation: ValidationWorkspaceState;
  setValidation: (update: Partial<ValidationWorkspaceState>) => void;
  sessionName: string;
  setSessionName: (name: string) => void;
  modelVersion: string;
  setModelVersion: (v: string) => void;
  digitalTwinId: string;
  setDigitalTwinId: (id: string) => void;
  activeQuestionId: string | null;
  setActiveQuestionId: (id: string | null) => void;
  activeInvestigationId: string | null;
  setActiveInvestigationId: (id: string | null) => void;
  activeExperimentId: string | null;
  setActiveExperimentId: (id: string | null) => void;
  activeOptimizationId: string | null;
  setActiveOptimizationId: (id: string | null) => void;
  activeCandidateId: string | null;
  setActiveCandidateId: (id: string | null) => void;
  activeProposalId: string | null;
  setActiveProposalId: (id: string | null) => void;
  activeDecisionId: string | null;
  setActiveDecisionId: (id: string | null) => void;
  activeVehicleContext: ActiveVehicleContext;
  /**
   * The workspace's run, confirmed against the run registry. Null unless the registry returned it.
   *
   * `simulation.activeRunId` is a memory: it is written to localStorage and outlives the run it
   * names, because a trial reset deletes the account's runs and re-seeds a new one under a new
   * label. Every surface that prints a run id reads this instead, so a page cannot name a run the
   * database does not have.
   */
  confirmedRunId: string | null;
  /** How far the confirmation of `simulation.activeRunId` has got. */
  runCheck: RunCheck;
  resetToDefaults: () => void;
}

/**
 * "none"       the workspace remembers no run
 * "checking"   a remembered run id is being checked against the registry
 * "confirmed"  the registry returned it
 * "missing"    the registry answered 404: it was reset out from under this browser, and the id
 *              has been cleared from the workspace
 * "unverified" the registry could not be reached, so nothing may claim the run exists
 */
export type RunCheck = "none" | "checking" | "confirmed" | "missing" | "unverified";

export const DEFAULT_VEHICLE_ID = "gt3-spec-baseline";
export const DEFAULT_SETUP_ID = "setup-spa-v28";
export const DEFAULT_TRACK_ID = "spa-francorchamps";

export const DEFAULT_VEHICLE: VehicleState = {
  id: "gt3-spec-baseline",
  name: "GT3 class-typical baseline (not measured)",
  version: "1320 kg / 395 kW, class-typical",
  mass_kg: 1320,
  wheelbase_m: 2.65,
  track_width_m: 1.62,
  cg_height_m: 0.42,
};

export const DEFAULT_SETUP: SetupState = {
  id: "setup-spa-v28",
  name: "Class-typical aero setup (not a revision)",
  version: "no revision",
  k_spring_front: 32000,
  k_spring_rear: 38000,
  c_damper_front: 2400,
  c_damper_rear: 2800,
  k_arb_front: 45000,
  k_arb_rear: 22000,
  ride_height_front_mm: 28,
  ride_height_rear_mm: 42,
  camber_front_deg: -3.2,
  toe_front_deg: 0.1,
};

const DEFAULT_TRACK: TrackState = {
  id: "spa-francorchamps",
  name: "Circuit de Spa-Francorchamps",
  length_m: 7004,
  grip_multiplier: 1.0,
  weather: "DRY",
  track_temp_c: 28.5,
};

// No measured tire data exists in this workspace. The previous default named a
// real product ("Pirelli P Zero C3 Soft"), which reads as though its data were
// loaded and fitted; it was not. The ApexSim tire model also takes no pressure
// input (see its own docstring), so these pressures are recorded context only,
// not something any solver consumes. A .tir file or a tire test run from the
// team is what would replace this.
const DEFAULT_TIRE: TireState = {
  id: "tire-unmeasured-mf52",
  name: "Unnamed MF5.2 reference tire (no measured data)",
  model_type: "MF5.2",
  nominal_pressure_kpa: 145,
  front_pressure_kpa: 145,
  rear_pressure_kpa: 140,
};

const DEFAULT_TELEMETRY: TelemetryWorkspaceState = {
  sessionId: "sess-live",
  datasetName: "sample_spa_gt3.csv",
  sampleRateHz: 100,
  isStreaming: false,
  isReplaying: false,
  channelsCount: 32,
  status: "IDLE",
};

const DEFAULT_SIMULATION: SimulationWorkspaceState = {
  activeRunId: null,
  jobId: null,
  simulationType: "quarter_car",
  status: "IDLE",
  progress: 0,
  startedAt: null,
  completedAt: null,
  // The solver name is what the backend calls, but the version and build strings
  // below used to be invented ("1.13.0", "PROD-2026.09.03"): nothing reads them
  // from the running process. They are explicit unknowns until a run reports
  // its own scipy version and build id.
  solverInfo: {
    solver: "scipy.integrate.solve_ivp (RK45)",
    version: "not reported by this build",
    backend: "NumPy / SciPy Vectorized C-Extension",
    build: "unversioned local build",
  },
  lastResult: null,
  error: null,
};

const DEFAULT_OPTIMIZATION: OptimizationWorkspaceState = {
  optimizationId: null,
  status: "IDLE",
  objective: "HANDLING",
  targetLapTimeDelta_s: -0.087,
  results: null,
};

const DEFAULT_VALIDATION: ValidationWorkspaceState = {
  status: "SIMULATION ONLY (UNCORRELATED)",
  score: 0.0,
  correlation_pct: 0.0,
  // These four rows are fixed text, not checks that run. Three of them used to
  // read "pass" on every workspace whatever the data; a pass is a claim that
  // something was evaluated and held.
  checks: [
    { label: "Pacejka MF5.2 Tire Slip Envelope", status: "not_run", detail: "Not computed: no run has evaluated the slip envelope in this workspace." },
    { label: "Damper Velocity Non-Linearity", status: "not_run", detail: "Not computed: no damper data has been loaded, so no curve is active." },
    { label: "Telemetry MoTeC Correlation", status: "warn", detail: "No empirical telemetry uploaded. Forward physics simulation only." },
    { label: "Kinematics Instant Roll Center", status: "not_run", detail: "Not computed: no kinematics solve has run in this workspace." }
  ],
  explanation: "Uncorrelated forward physics simulation. Epistemic status: SIMULATION ONLY. Upload physical telemetry to evaluate Nash-Sutcliffe R².",
};

const WorkspaceContext = createContext<WorkspaceContextType | null>(null);

const STORAGE_KEY = "suspensionlab_workspace_state_v1";
const DEFAULT_SESSION_NAME = "Spa FP2 Engineering Investigation";
// "VehicleModel-7DOF-v12.4" read as a released model revision; no model in this
// repository carries that version string. A run that reports its own version
// replaces this.
const DEFAULT_MODEL_VERSION = "unversioned 7-DOF quarter car";

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  // A signed-out visitor can still be carrying a remembered run id from a previous session. There
  // is no session to confirm it with, so nothing may print it: the id is unverified, not a run.
  const { user } = useAuth();
  const userId = user?.user_id ?? null;
  const [mode, setModeState] = useState<WorkspaceMode>("PRODUCTION");
  const [vehicle, setVehicleState] = useState<VehicleState>(DEFAULT_VEHICLE);
  const [pageVehicle, setPageVehicleState] = useState<PageVehicle | null>(null);
  const [setup, setSetupState] = useState<SetupState>(DEFAULT_SETUP);
  const [track, setTrackState] = useState<TrackState>(DEFAULT_TRACK);
  const [tire, setTireState] = useState<TireState>(DEFAULT_TIRE);
  const [telemetry, setTelemetryState] = useState<TelemetryWorkspaceState>(DEFAULT_TELEMETRY);
  const [simulation, setSimulationState] = useState<SimulationWorkspaceState>(DEFAULT_SIMULATION);
  const [optimization, setOptimizationState] = useState<OptimizationWorkspaceState>(DEFAULT_OPTIMIZATION);
  const [validation, setValidationState] = useState<ValidationWorkspaceState>(DEFAULT_VALIDATION);
  const [sessionName, setSessionNameState] = useState<string>(DEFAULT_SESSION_NAME);
  const [modelVersion, setModelVersionState] = useState<string>(DEFAULT_MODEL_VERSION);
  const [digitalTwinId, setDigitalTwinIdState] = useState<string>("active");
  const [confirmedRunId, setConfirmedRunId] = useState<string | null>(null);
  const [runCheck, setRunCheck] = useState<RunCheck>("none");

  // Workflow continuity IDs
  const [activeQuestionId, setActiveQuestionIdState] = useState<string | null>(null);
  const [activeInvestigationId, setActiveInvestigationIdState] = useState<string | null>(null);
  const [activeExperimentId, setActiveExperimentIdState] = useState<string | null>(null);
  const [activeOptimizationId, setActiveOptimizationIdState] = useState<string | null>(null);
  const [activeCandidateId, setActiveCandidateIdState] = useState<string | null>(null);
  const [activeProposalId, setActiveProposalIdState] = useState<string | null>(null);
  const [activeDecisionId, setActiveDecisionIdState] = useState<string | null>(null);

  // Restore from localStorage and sessionStorage on mount
  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed.mode) setModeState(parsed.mode);
        if (parsed.vehicle) setVehicleState(parsed.vehicle);
        if (parsed.setup) setSetupState(parsed.setup);
        if (parsed.track) setTrackState(parsed.track);
        if (parsed.tire) setTireState(parsed.tire);
        if (parsed.simulation) setSimulationState(parsed.simulation);
        if (parsed.validation) setValidationState(parsed.validation);
        if (parsed.sessionName) setSessionNameState(parsed.sessionName);
        if (parsed.modelVersion) setModelVersionState(parsed.modelVersion);
        if (parsed.digitalTwinId) setDigitalTwinIdState(parsed.digitalTwinId);
        if (parsed.activeQuestionId) setActiveQuestionIdState(parsed.activeQuestionId);
        if (parsed.activeInvestigationId) setActiveInvestigationIdState(parsed.activeInvestigationId);
        if (parsed.activeExperimentId) setActiveExperimentIdState(parsed.activeExperimentId);
        if (parsed.activeOptimizationId) setActiveOptimizationIdState(parsed.activeOptimizationId);
        if (parsed.activeCandidateId) setActiveCandidateIdState(parsed.activeCandidateId);
        if (parsed.activeProposalId) setActiveProposalIdState(parsed.activeProposalId);
        if (parsed.activeDecisionId) setActiveDecisionIdState(parsed.activeDecisionId);
      }

      // Check sessionStorage overrides
      const sessExp = sessionStorage.getItem("suspensionlab_active_exp_id");
      if (sessExp) setActiveExperimentIdState(sessExp);
      const sessProp = sessionStorage.getItem("suspensionlab_active_proposal_id");
      if (sessProp) setActiveProposalIdState(sessProp);
      const sessOpt = sessionStorage.getItem("suspensionlab_active_opt_id");
      if (sessOpt) setActiveOptimizationIdState(sessOpt);
    } catch {}
  }, []);

  // A remembered run id is a claim about the database, so the database confirms it before any
  // surface prints it. The workspace kept `simulation.activeRunId` in localStorage (see STORAGE_KEY
  // above), and a trial reset deletes the account's runs and re-seeds one under a new label
  // (scripts/reset_trial.py). The browser then holds an id that no longer exists, and on the 13 Dec
  // build the landing page printed it in four places, including a converged solve for it.
  //
  // 404 is the only answer that clears it: any other failure (backend asleep, 5xx) leaves the id in
  // place and reports "unverified", because a network problem is not evidence that the run is gone.
  useEffect(() => {
    const remembered = simulation.activeRunId;
    if (!remembered || !userId) {
      setConfirmedRunId(null);
      setRunCheck("none");
      return;
    }

    let cancelled = false;
    setConfirmedRunId(null);
    setRunCheck("checking");

    // A hung request must not hold the page in "checking" for ever: the surfaces downstream wait
    // for this answer before they fetch. After ten seconds the run is simply unverified.
    const giveUp = setTimeout(() => {
      if (cancelled) return;
      setRunCheck((prev) => (prev === "checking" ? "unverified" : prev));
    }, 10000);

    ReportsApi.getRun(remembered)
      .then(() => {
        if (cancelled) return;
        clearTimeout(giveUp);
        setConfirmedRunId(remembered);
        setRunCheck("confirmed");
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        clearTimeout(giveUp);
        setConfirmedRunId(null);
        if (runCheckFailure(err) === "missing") {
          setRunCheck("missing");
          setSimulationState((prev) =>
            prev.activeRunId === remembered
              ? { ...prev, activeRunId: null, status: "IDLE", progress: 0, lastResult: null }
              : prev
          );
        } else {
          setRunCheck("unverified");
        }
      });

    return () => {
      cancelled = true;
      clearTimeout(giveUp);
    };
  }, [simulation.activeRunId, userId]);

  // Sync to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          mode,
          vehicle,
          setup,
          track,
          tire,
          sessionName,
          modelVersion,
          digitalTwinId,
          activeQuestionId,
          activeInvestigationId,
          activeExperimentId,
          activeOptimizationId,
          activeCandidateId,
          activeProposalId,
          activeDecisionId,
          simulation: {
            ...simulation,
            lastResult: null, // do not bloat storage
          },
          validation,
        })
      );
    } catch {}
  }, [
    mode,
    vehicle,
    setup,
    track,
    tire,
    sessionName,
    modelVersion,
    digitalTwinId,
    activeQuestionId,
    activeInvestigationId,
    activeExperimentId,
    activeOptimizationId,
    activeCandidateId,
    activeProposalId,
    activeDecisionId,
    simulation,
    validation,
  ]);

  const setMode = useCallback((m: WorkspaceMode) => setModeState(m), []);
  const setVehicle = useCallback((up: Partial<VehicleState>) => setVehicleState((p) => ({ ...p, ...up })), []);
  const setPageVehicle = useCallback((v: PageVehicle | null) => setPageVehicleState(v), []);
  const setSetup = useCallback((up: Partial<SetupState>) => setSetupState((p) => ({ ...p, ...up })), []);
  const setTrack = useCallback((up: Partial<TrackState>) => setTrackState((p) => ({ ...p, ...up })), []);
  const setTire = useCallback((up: Partial<TireState>) => setTireState((p) => ({ ...p, ...up })), []);
  const setTelemetry = useCallback((up: Partial<TelemetryWorkspaceState>) => setTelemetryState((p) => ({ ...p, ...up })), []);
  const setSimulation = useCallback((up: Partial<SimulationWorkspaceState>) => setSimulationState((p) => ({ ...p, ...up })), []);
  const setOptimization = useCallback((up: Partial<OptimizationWorkspaceState>) => setOptimizationState((p) => ({ ...p, ...up })), []);
  const setValidation = useCallback((up: Partial<ValidationWorkspaceState>) => setValidationState((p) => ({ ...p, ...up })), []);
  const setSessionName = useCallback((name: string) => setSessionNameState(name), []);
  const setModelVersion = useCallback((v: string) => setModelVersionState(v), []);
  const setDigitalTwinId = useCallback((id: string) => setDigitalTwinIdState(id), []);

  const setActiveQuestionId = useCallback((id: string | null) => {
    setActiveQuestionIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_question_id", id);
      else sessionStorage.removeItem("suspensionlab_active_question_id");
    } catch {}
  }, []);

  const setActiveInvestigationId = useCallback((id: string | null) => {
    setActiveInvestigationIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_investigation_id", id);
      else sessionStorage.removeItem("suspensionlab_active_investigation_id");
    } catch {}
  }, []);

  const setActiveExperimentId = useCallback((id: string | null) => {
    setActiveExperimentIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_exp_id", id);
      else sessionStorage.removeItem("suspensionlab_active_exp_id");
    } catch {}
  }, []);

  const setActiveOptimizationId = useCallback((id: string | null) => {
    setActiveOptimizationIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_opt_id", id);
      else sessionStorage.removeItem("suspensionlab_active_opt_id");
    } catch {}
  }, []);

  const setActiveCandidateId = useCallback((id: string | null) => {
    setActiveCandidateIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_cand_id", id);
      else sessionStorage.removeItem("suspensionlab_active_cand_id");
    } catch {}
  }, []);

  const setActiveProposalId = useCallback((id: string | null) => {
    setActiveProposalIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_proposal_id", id);
      else sessionStorage.removeItem("suspensionlab_active_proposal_id");
    } catch {}
  }, []);

  const setActiveDecisionId = useCallback((id: string | null) => {
    setActiveDecisionIdState(id);
    try {
      if (id) sessionStorage.setItem("suspensionlab_active_decision_id", id);
      else sessionStorage.removeItem("suspensionlab_active_decision_id");
    } catch {}
  }, []);

  // Honest labels: until the user loads a real profile, the built-in starting values
  // are NOT shown as if they were the user's vehicle, setup or session. The numeric
  // defaults still seed the studios; only the displayed/recorded context is neutral.
  const vehicleIsDefault = vehicle.id === DEFAULT_VEHICLE.id;
  const setupIsDefault = setup.id === DEFAULT_SETUP.id;
  const trackIsDefault = track.id === DEFAULT_TRACK.id;
  const sessionIsDefault = sessionName === DEFAULT_SESSION_NAME;
  const modelIsDefault = modelVersion === DEFAULT_MODEL_VERSION;
  const activeVehicleContext: ActiveVehicleContext = {
    vehicle: vehicleIsDefault ? "No vehicle selected" : vehicle.name,
    vehicleVersion: vehicleIsDefault ? "" : vehicle.version,
    setup: setupIsDefault ? "No setup selected" : setup.name,
    setupVersion: setupIsDefault ? "" : setup.version,
    track: trackIsDefault ? "No track selected" : track.name,
    session: sessionIsDefault ? "No session" : sessionName,
    modelVersion: modelIsDefault ? "" : modelVersion,
    // "sess-live" is the built-in default, not a session anything opened: neutralise it like the
    // session name above, so no surface can print it as a live session.
    telemetrySession:
      telemetry.sessionId && telemetry.sessionId !== DEFAULT_TELEMETRY.sessionId
        ? telemetry.sessionId
        : "No telemetry session",
  };

  const resetToDefaults = useCallback(() => {
    setVehicleState(DEFAULT_VEHICLE);
    setSetupState(DEFAULT_SETUP);
    setTrackState(DEFAULT_TRACK);
    setTireState(DEFAULT_TIRE);
    setTelemetryState(DEFAULT_TELEMETRY);
    setSimulationState(DEFAULT_SIMULATION);
    setOptimizationState(DEFAULT_OPTIMIZATION);
    setValidationState(DEFAULT_VALIDATION);
    setSessionNameState("Spa FP2 Engineering Investigation");
    setModelVersionState(DEFAULT_MODEL_VERSION);
    setDigitalTwinIdState("active");
    setActiveQuestionIdState(null);
    setActiveInvestigationIdState(null);
    setActiveExperimentIdState(null);
    setActiveOptimizationIdState(null);
    setActiveCandidateIdState(null);
    setActiveProposalIdState(null);
    setActiveDecisionIdState(null);
    try {
      sessionStorage.clear();
    } catch {}
  }, []);

  return (
    <WorkspaceContext.Provider
      value={{
        mode,
        setMode,
        pageVehicle,
        setPageVehicle,
        vehicle,
        setVehicle,
        setup,
        setSetup,
        track,
        setTrack,
        tire,
        setTire,
        telemetry,
        setTelemetry,
        simulation,
        setSimulation,
        optimization,
        setOptimization,
        validation,
        setValidation,
        sessionName,
        setSessionName,
        modelVersion,
        setModelVersion,
        digitalTwinId,
        setDigitalTwinId,
        activeQuestionId,
        setActiveQuestionId,
        activeInvestigationId,
        setActiveInvestigationId,
        activeExperimentId,
        setActiveExperimentId,
        activeOptimizationId,
        setActiveOptimizationId,
        activeCandidateId,
        setActiveCandidateId,
        activeProposalId,
        setActiveProposalId,
        activeDecisionId,
        setActiveDecisionId,
        activeVehicleContext,
        confirmedRunId,
        runCheck,
        resetToDefaults,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within a WorkspaceProvider");
  }
  return ctx;
}
