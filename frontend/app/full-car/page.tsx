
// Full Car Page

"use client";
import { FULL_CAR_BASIS, fullCarCornerLabel, FULL_CAR_BASIS_NOTE } from "../../lib/axleCornerLabels";
import { decideProfileLoad } from "../../lib/profileLoad";
import { useState, useRef, Suspense, useMemo, useEffect, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import { useJobPolling } from "../../hooks/useJobPolling";
import { promptModal } from "../../components/sim/ModalHost";
import { FULL_CAR_MASS_INPUT_LABEL, fullCarMassNote, fullCarTotalMassKg } from "../../lib/fullCarMass";
import { ParamSection, ParameterInput } from "../../components/sim/ParameterControls";
import { useFieldProvenance } from "../../hooks/useFieldProvenance";
import { keysCarriedBy } from "../../lib/numberProvenance";

/** The full-car inputs that carry a provenance badge. */
type FullCarNumberKey =
  | "m_s" | "I_x" | "I_y" | "L" | "weight_dist"
  | "m_uf" | "k_sf" | "c_f" | "k_arb_f" | "tw_f"
  | "m_ur" | "k_sr" | "c_r" | "k_arb_r" | "tw_r"
  | "speed_kph" | "p_amp";

const FULL_CAR_KEYS: FullCarNumberKey[] = [
  "m_s", "I_x", "I_y", "L", "weight_dist",
  "m_uf", "k_sf", "c_f", "k_arb_f", "tw_f",
  "m_ur", "k_sr", "c_r", "k_arb_r", "tw_r",
  "speed_kph", "p_amp",
];

/**
 * Why an untouched full-car input is labelled ASSUMED_DEFAULT: these are the
 * page's own generic 7-DOF example car, not a measurement of any particular
 * car. Loading a saved setup or a preset records that source instead.
 */
const FULL_CAR_DEFAULT_ORIGIN_REASON =
  "generic 7-DOF example car in app/full-car/page.tsx (1200 kg, Ix 400 / Iy 1800 kg m^2, 2.6 m wheelbase, 50/50, 30/35 kN/m springs). Not a measurement of your car.";

import {
  Play, Settings2, AlertTriangle,
  Activity, Save, X, TrendingUp, BarChart3,
  GitBranch, Crosshair, Undo2, Redo2, RotateCcw
} from "lucide-react";
import NextStepLink from "../../components/NextStepLink";
import { apiFetch } from "../../lib/api";
import { formatApiError } from "../../lib/api_client";
import { ARB_WHEEL_RATE_UNIT } from "../../lib/units";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import PDFExport, { type PinnedLedgerRow } from "../../components/PDFExport";
import { fullCarExportMetrics } from "../../lib/exportMetrics";
import { formatModesToast } from "../../lib/reportHonesty";
import type { LedgerRow } from "../../components/v2/instruments/LedgerTable";
import { fullCarLedgerRows } from "../../lib/v2/ledgers";
import StudioCockpit from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import PanelChips from "../../components/studio/PanelChips";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { fullCarVehicleLabel } from "../../lib/v2/studioVehicleLabel";
import { type SolveStage, longSolveNote, solveElapsedSeconds, solveProgressText } from "../../lib/solveProgress";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { FCAR_INVENTORY, FCAR_PANELS } from "./inventory";
import VerdictRail from "../../components/v2/VerdictRail";
import LedgerDock from "../../components/v2/instruments/LedgerDock";
import { problemFromResponse, problemFromThrown, networkProblem, isNetworkFailure, asProblem, isSessionProblem, isAccessProblem, type ApiProblem } from "../../lib/apiProblem";
import SessionEndedNotice from "../../components/sim/SessionEndedNotice";
import { verdictStatus } from "../../lib/v2/status";
import { toPinnedPdfRows } from "../../lib/v2/ledgers";

import DataExport from "../../components/DataExport";
import PlanGate from "../../components/PlanGate";
import ComparePanel from "../../components/ComparePanel";
import SimHistory, { saveSimulationToHistory } from "../../components/SimHistory";
import { useAuth } from "../../contexts/AuthContext";
import { useClearEndedSession } from "../../hooks/useClearEndedSession";

import ModelValidity, { ValidityReport, resolveValidityTier } from "../../components/ModelValidity";
import Plot from "../../components/sim/Plot";
import KPICard from "../../components/sim/KPICard";
import PlotBox from "../../components/sim/PlotBox";
import { darkLayout, DARK_BASE } from "../../components/sim/theme";
import { maxOf, minOf } from "../../lib/array";
import EmptyState from "../../components/v2/EmptyState";
import FourFootprintsSVG from "../../components/v2/instruments/FourFootprintsSVG";
import type { FullCarLoadParams } from "../../lib/v2/phase4";
import { SPRING_RATE_AXIS_TEXT } from "../../lib/springRateAxis";

import { arbRateLabel } from "../../lib/arbRateAxis";

/** The full-car solver takes k_arb_f and k_arb_r at the wheel, and the field is quoted in
 *  ARB_WHEEL_RATE_UNIT; lib/units.ts documents the other quantity that also travels as an
 *  "ARB rate" (roll stiffness, Nm/rad), which this page does not take. */
export const fullCarArbLabel = (axle: "Front" | "Rear") => `${axle} ${arbRateLabel("wheel")}`;

/** full_car.py models four corners and applies the motion ratio (its heave stiffness is
 *  2(k_sf + k_sr) MR^2), so the spring field is a rate at the spring seat, per corner. */
export const fullCarSpringRateLabel = (axle: "Front" | "Rear") =>
  `${axle} Spring Rate (${FULL_CAR_BASIS}, ${SPRING_RATE_AXIS_TEXT.seat})`;

// One WebGL canvas on this route, loaded only in the browser.
const AttitudeModel3D = dynamic(() => import("../../components/v2/instruments/AttitudeModel3D"), {
  ssr: false,
  loading: () => <p className="text-xs text-[#8a909a] m-0">Loading 3D view</p>,
});

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");

const TABS = [
  { label: "Footprints & Attitude", icon: GitBranch },
  { label: "Time Domain",           icon: TrendingUp },
  { label: "Pitch & Roll",          icon: GitBranch },
  { label: "Load Transfer",         icon: BarChart3 },
  { label: "PSD Analysis",          icon: Crosshair },
];

/** The five views this page can show, in the cockpit's own vocabulary. */
/**
 * Tab index -> panel id. The ids live in ./inventory so the checklist the tests run and the
 * sections this page mounts cannot drift apart.
 */
const PANEL_FOR_TAB: string[] = [
  "fcar.panel.footprints",
  "fcar.panel.time_domain",
  "fcar.panel.pitch_roll",
  "fcar.panel.load_transfer",
  "fcar.panel.psd_analysis",
];

// ─── Plotly dark-theme base ──────────────────────────────────────────────────
type Status = "good" | "warn" | "bad" | "neutral";
type Toast  = { msg: string; type: "success" | "error" };

interface FullCarPreset {
  id: string;
  name: string;
  category: string;
  description: string;
  params: {
    m_s: number;
    I_x: number;
    I_y: number;
    m_uf: number;
    m_ur: number;
    k_sf: number;
    k_sr: number;
    c_f: number;
    c_r: number;
    k_arb_f: number;
    k_arb_r: number;
    L: number;
    weight_dist: number;
    tw_f: number;
    tw_r: number;
    speed_kph: number;
    p_amp: number;
  };
}

const FULL_CAR_PRESETS: FullCarPreset[] = [
  {
    id: "sports_saloon",
    name: "Sports Saloon (Default)",
    category: "Road Car",
    description: "Balanced 7-DOF sports sedan with moderate roll & pitch stiffness.",
    params: {
      m_s: 1200.0, I_x: 400.0, I_y: 1800.0, m_uf: 40.0, m_ur: 40.0,
      k_sf: 30000.0, k_sr: 35000.0, c_f: 2500.0, c_r: 3000.0,
      k_arb_f: 20000.0, k_arb_r: 10000.0, L: 2.6, weight_dist: 50.0,
      tw_f: 1.6, tw_r: 1.6, speed_kph: 72.0, p_amp: 0.05,
    },
  },
  {
    id: "compact_hatch",
    name: "Compact Hatchback",
    category: "Road Car",
    description: "FWD passenger hatchback with front-biased static mass and compliant ride.",
    params: {
      m_s: 1120.0, I_x: 340.0, I_y: 1650.0, m_uf: 32.0, m_ur: 30.0,
      k_sf: 18000.0, k_sr: 20000.0, c_f: 1500.0, c_r: 1600.0,
      k_arb_f: 12000.0, k_arb_r: 6000.0, L: 2.55, weight_dist: 60.0,
      tw_f: 1.52, tw_r: 1.50, speed_kph: 72.0, p_amp: 0.03,
    },
  },
  {
    id: "gt3_race",
    name: "GT3 Race Car",
    category: "Racing",
    description: "FIA GT3 chassis with stiff wheel rates, high roll resistance, and aero platform.",
    params: {
      m_s: 1180.0, I_x: 380.0, I_y: 1650.0, m_uf: 40.0, m_ur: 42.0,
      k_sf: 75000.0, k_sr: 85000.0, c_f: 4800.0, c_r: 5200.0,
      k_arb_f: 45000.0, k_arb_r: 24000.0, L: 2.70, weight_dist: 48.0,
      tw_f: 1.66, tw_r: 1.64, speed_kph: 140.0, p_amp: 0.02,
    },
  },
  {
    id: "formula_student",
    name: "Formula Student",
    category: "Racing",
    description: "Lightweight FSAE single-seater (240 kg sprung, low roll/pitch inertia).",
    params: {
      m_s: 240.0, I_x: 45.0, I_y: 110.0, m_uf: 14.0, m_ur: 15.0,
      k_sf: 55000.0, k_sr: 60000.0, c_f: 1800.0, c_r: 1800.0,
      k_arb_f: 18000.0, k_arb_r: 12000.0, L: 1.58, weight_dist: 47.0,
      tw_f: 1.22, tw_r: 1.20, speed_kph: 80.0, p_amp: 0.015,
    },
  },
  {
    id: "full_size_suv",
    name: "Full-Size SUV",
    category: "Off-Road",
    description: "Heavy high-inertia SUV tuned for deep stroke and obstacle absorption.",
    params: {
      m_s: 2150.0, I_x: 780.0, I_y: 3400.0, m_uf: 60.0, m_ur: 65.0,
      k_sf: 26000.0, k_sr: 30000.0, c_f: 3600.0, c_r: 4000.0,
      k_arb_f: 16000.0, k_arb_r: 10000.0, L: 2.95, weight_dist: 53.0,
      tw_f: 1.68, tw_r: 1.68, speed_kph: 70.0, p_amp: 0.06,
    },
  },
  {
    id: "lmp_prototype",
    name: "LMP Prototype",
    category: "Racing",
    description: "Endurance prototype with ultra-stiff heave/roll control.",
    params: {
      m_s: 880.0, I_x: 240.0, I_y: 1150.0, m_uf: 24.0, m_ur: 26.0,
      k_sf: 125000.0, k_sr: 140000.0, c_f: 6500.0, c_r: 7200.0,
      k_arb_f: 60000.0, k_arb_r: 35000.0, L: 2.95, weight_dist: 46.0,
      tw_f: 1.65, tw_r: 1.62, speed_kph: 180.0, p_amp: 0.01,
    },
  },
];

interface FullCarResults {
  error?: boolean;
  message?: string;
  psd_freqs?: number[];
  psd_values?: number[];
  f_n_heave: number;
  f_n_roll: number;
  f_n_pitch: number;
  roll_stiffness_dist: number;
  rms_heave_accel: number;
  rms_pitch_accel: number;
  rms_roll_accel: number;
  lateral_load_transfer_f: number[];
  lateral_load_transfer_r: number[];
  time: number[];
  z_s: number[];
  z_ufl: number[];
  z_url: number[];
  theta: number[];
  phi: number[];
  ddz_s: number[];
  ddtheta: number[];
  ddphi: number[];
  dtheta: number[];
  dphi: number[];
  [key: string]: any;
}

type FullCarState = FullCarResults | { error: boolean; message: string; [key: string]: any };

function FullCarDashboard() {
  const searchParams = useSearchParams();
  const { authHeader, fetchWithAuth } = useAuth();
  const { pollJob } = useJobPolling();

  const [isRunning, setIsRunning] = useState(false);
  // A solve reports nothing until it returns, so the page shows the stage it is
  // on and how long it has been waiting; without that a 4 s solve and a 100 s
  // solve read identically.
  const [solveStartedAt, setSolveStartedAt] = useState<number | null>(null);
  const [solveStage, setSolveStage] = useState<SolveStage>("request");
  const [solveNow, setSolveNow] = useState<number>(() => Date.now());
  useEffect(() => {
    if (!isRunning) {
      setSolveStartedAt(null);
      return;
    }
    setSolveNow(Date.now());
    const timer = setInterval(() => setSolveNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [isRunning]);
  const solveElapsed = solveElapsedSeconds(solveStartedAt, solveNow);
  const solveNote = longSolveNote(solveElapsed);
  const [isSaving,  setIsSaving]  = useState(false);
  const [results,   setResults]   = useState<FullCarState | null>(null);
  const [lastValidResults, setLastValidResults] = useState<FullCarResults | null>(null);
  const [simError, setSimError] = useState<ApiProblem | null>(null);
  // A re-auth that succeeds clears an ended-session state at that moment, not at the
  // next run; the verdict and the session notice both read this one value.
  useClearEndedSession(simError, () => setSimError(null));
  const [validity, setValidity] = useState<ValidityReport | null>(null);
  const [activeTab, setActiveTab] = useState(0);
  const layers = useStudioLayers("full-car");
  // Every panel stays mounted: the mode only decides which one carries the hidden class, so a
  // solved run and the scrub position survive the Compact/Full toggle.
  const visibility = panelVisibility(layers.mode, FCAR_PANELS, layers.pinned, PANEL_FOR_TAB[activeTab]);
  const [scrubIdx, setScrubIdx] = useState(0);
  // Load-relevant parameters of the run that produced the current results (k_t is the value the payload sends).
  const runLoadParamsRef = useRef<FullCarLoadParams | null>(null);
  const [toast,     setToast]     = useState<Toast | null>(null);

  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo({
    m_s: 1200.0, I_x: 400.0, I_y: 1800.0, m_uf: 40.0, m_ur: 40.0, k_sf: 30000.0, k_sr: 35000.0,
    c_f: 2500.0, c_r: 3000.0, k_arb_f: 20000.0, k_arb_r: 10000.0, L: 2.6, weight_dist: 50.0,
    tw_f: 1.6, tw_r: 1.6, speed_kph: 72.0, p_amp: 0.05
  });

  // Where each editable number came from. The page's own note already says the car is a
  // generic example; this puts that statement on each number, and records a saved setup
  // or a preset as the source when one is loaded.
  const fieldOrigin = useFieldProvenance(FULL_CAR_DEFAULT_ORIGIN_REASON);
  const paramProps = (key: FullCarNumberKey) => ({
    provenance: fieldOrigin.origin(key).kind,
    provenanceReason: fieldOrigin.origin(key).reason,
    onChange: (v: number) => {
      fieldOrigin.markEdited(key);
      setParams((prev: any) => ({ ...prev, [key]: v }));
    },
  });

  // The status bar names one vehicle for the workspace; this page loads its own
  // 7-DOF parameter set, so the header names what this studio actually runs.
  const { setPageVehicle } = useWorkspace();
  const pageVehicleLabel = useMemo(
    () => fullCarVehicleLabel({ m_s: params.m_s, m_uf: params.m_uf, m_ur: params.m_ur, weight_dist: params.weight_dist }),
    [params.m_s, params.m_uf, params.m_ur, params.weight_dist],
  );
  useEffect(() => {
    setPageVehicle(pageVehicleLabel);
    return () => setPageVehicle(null);
  }, [setPageVehicle, pageVehicleLabel]);

  const showToast = (msg: string, type: Toast["type"]) => { setToast({ msg, type }); setTimeout(() => setToast(null), 3500); };

  useEffect(() => {
    const profileId = searchParams.get("load");
    if (!profileId) return;
    fetchWithAuth(`/api/v1/profiles/${profileId}`)
      .then((r) => { if (!r.ok) throw new Error(); return r.json(); })
      .then((data) => {
        // A setup saved for another model describes a different car here: the same
        // m_uf is an axle total on /half-car and one corner on this page.
        const verdict = decideProfileLoad("full-car", data);
        if (!verdict.load) {
          showToast(verdict.message, "error");
          return;
        }
        if (data.params) {
          setParams((prev: any) => ({ ...prev, ...data.params }));
          // Only the fields the saved setup actually carried are the user's own. A profile
          // saved before a field existed leaves that field on its default, and marking it
          // YOURS would claim a number the record never held.
          for (const key of keysCarriedBy(data.params, FULL_CAR_KEYS)) {
            fieldOrigin.markFromUserRecord(key, `loaded from your saved setup "${data.name}" in the Garage`);
          }
          showToast(`Loaded "${data.name}" from Garage`, "success");
        }
      })
      .catch(() => showToast("Could not load profile", "error"));
  }, [searchParams]);

  const buildPayload = () => {
    const b = params.L * (params.weight_dist / 100.0);
    const a = params.L - b;
    runLoadParamsRef.current = { m_s: params.m_s, m_uf: params.m_uf, m_ur: params.m_ur, a, b, k_tf: 250000.0, k_tr: 250000.0 };
    return {
      params: { m_s: params.m_s, I_x: params.I_x, I_y: params.I_y, m_uf: params.m_uf, m_ur: params.m_ur, k_sf: params.k_sf, k_sr: params.k_sr, c_f: params.c_f, c_r: params.c_r, k_arb_f: params.k_arb_f, k_arb_r: params.k_arb_r, k_tf: 250000.0, k_tr: 250000.0, L: params.L, a: a, b: b, tw_f: params.tw_f, tw_r: params.tw_r, speed_mps: params.speed_kph / 3.6, c_tf: 0.0, c_tr: 0.0 },
      profile: { profile_type: "step", amplitude: params.p_amp, frequency: 2.0, duration: 5.0 },
    };
  };

  const evaluateFullCarValidity = (res: FullCarResults): ValidityReport => {
    const maxRollDeg = res.phi ? Math.max(...res.phi.map(p => Math.abs(p * 180 / Math.PI))) : 0;
    const maxPitchDeg = res.theta ? Math.max(...res.theta.map(t => Math.abs(t * 180 / Math.PI))) : 0;
    const heaveAccel = res.rms_heave_accel ?? 0;
    
    const checks: ValidityReport["checks"] = [
      {
        label: "Roll Angle Domain (< 8°)",
        status: maxRollDeg < 5 ? "pass" : maxRollDeg < 8 ? "warn" : "fail",
        detail: `Peak roll = ${maxRollDeg.toFixed(2)}° (Linear multi-body suspension assumption)`,
      },
      {
        label: "Pitch Angle Domain (< 6°)",
        status: maxPitchDeg < 4 ? "pass" : maxPitchDeg < 6 ? "warn" : "fail",
        detail: `Peak pitch = ${maxPitchDeg.toFixed(2)}° (Small-angle LTI kinematic validity)`,
      },
      {
        label: "Heave Comfort (ISO 2631)",
        status: heaveAccel < 0.5 ? "pass" : heaveAccel < 1.2 ? "warn" : "fail",
        detail: `RMS Heave = ${heaveAccel.toFixed(3)} m/s²`,
      },
    ];

    const passCount = checks.filter(c => c.status === "pass").length;
    const warnCount = checks.filter(c => c.status === "warn").length;
    const score = Math.round((passCount * 100 + warnCount * 50) / checks.length);
    const band = score >= 80 ? "High" : score >= 50 ? "Medium" : "Low";

    return {
      score,
      band,
      summary: "7-DOF Full Car Multi-Body LTI State-Space Verification",
      checks,
    };
  };

  const runSimulation = async () => {
    setIsRunning(true);
    setSolveStartedAt(Date.now());
    setSolveStage("request");
    setSimError(null);
    try {
      const res = await fetchWithAuth("/api/v1/simulate/full-car", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        // Keep the status, problem type and request_id so a 401 reads as an ended
        // session instead of a solver failure.
        const body = await res.json().catch(() => null);
        const problem = problemFromResponse(res, body, "Simulation failed");
        setSimError(problem);
        showToast(problem.message, "error");
        setIsRunning(false);
        return;
      }
      const data = await res.json();
      if (data.job_id) setSolveStage("job");
      
      const onCompleted = (result: FullCarResults) => {
        setResults(result);
        setLastValidResults(result);
        setSimError(null);
        setValidity(evaluateFullCarValidity(result));
        saveSimulationToHistory("sl_sim_history_fcar", params, result);
        setIsRunning(false);
      };

      if (data.job_id) {
        pollJob({
          jobId: data.job_id,
          authHeader,
          onCompleted,
          onFailed: (msg) => {
            setSimError({ message: msg });
            showToast(msg, "error");
            setIsRunning(false);
          },
        });
      } else {
        onCompleted(data);
      }
    } catch (err) {
      const problem = isNetworkFailure(err)
        ? networkProblem()
        : problemFromThrown(err, formatApiError(err, "Full-car simulation failed"));
      setSimError(problem);
      showToast(problem.message, "error");
      setIsRunning(false);
    }
  };

  const saveProfile = async () => {
    if (isSaving) return;
    const name = await promptModal("Name this Full Car setup:", "Custom 7-DOF Setup");
    if (!name) return;
    setIsSaving(true);
    try {
      const r = await apiFetch("/api/v1/profiles/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, vehicle_type: "FULL_CAR", params })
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

  const psdRoll = useMemo(() => {
    if (!results || results.error) return null;
    if (!results.psd_freqs || !results.psd_values) return null;
    return {
      freqs: results.psd_freqs as number[],
      psd: results.psd_values as number[]
    };
  }, [results]);

  const activeResult = ((results && !results.error) ? results : lastValidResults) as FullCarResults | null;
  // Zero-lie gate: verdict requires a payload with a real solved value, not
  // an error shell or an empty object.
  const hasResults = Boolean(
    activeResult && !activeResult.error && typeof activeResult.f_n_heave === "number"
  );
  const isSessionFailure = isSessionProblem(asProblem(simError)) || isAccessProblem(asProblem(simError));
  const r = activeResult;
  // The page has no lateral-g input. Without one, the load-transfer arrays are numerical noise (about 1e-8 N), not a result.
  const hasLateral = Number((params as any)?.lateral_accel_g ?? 0) > 0;

  // V2 verdict, ledger and pinned PDF rows.
  const verdict = verdictStatus({ isRunning, error: simError, hasResults, validityTier: validity ? resolveValidityTier(validity) : null, hasBaseline: false });
  const ledgerSource = (r as any)?.run_id ? `solver run ${(r as any).run_id}` : "this session's solver run";
  const ledgerRows = useMemo(
    () => (hasResults ? fullCarLedgerRows(r as any, params as any, verdict.status, ledgerSource) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [hasResults, r, params, verdict.status, ledgerSource],
  );
  const [pinnedPdfRows, setPinnedPdfRows] = useState<PinnedLedgerRow[]>([]);
  const handlePinned = useCallback((rows: LedgerRow[]) => setPinnedPdfRows(toPinnedPdfRows(rows)), []);

  const fcNum = (v: unknown, d: number) => (hasResults && typeof v === "number" && Number.isFinite(v) ? v.toFixed(d) : "\u2014");
  return (
    <div className="h-full flex flex-col p-5 pt-3 gap-3 min-h-0">
      {toast && (
        <div role="alert" aria-live="polite" className={`fixed top-14 right-4 z-50 flex items-center gap-3 px-4 py-3 rounded-xl shadow-2xl border text-sm font-medium transition-all ${toast.type === "success" ? "bg-[#0a1f12] border-signal/40 text-signal" : "bg-[#1f0a0a] border-red-800/50 text-red-300"}`}>
          {toast.msg} <button onClick={() => setToast(null)} aria-label="Dismiss notification" className="opacity-50 hover:opacity-100 ml-1"><X size={13} /></button>
        </div>
      )}

      {/* Screen Reader Live Solver Announcer */}
      <div className="sr-only" role="status" aria-live="polite">
        {isRunning
          ? "Solving 7-DOF full car LTI system..."
          : results
          ? formatModesToast(results as { f_n_heave?: number; f_n_roll?: number; f_n_pitch?: number })
          : ""}
      </div>

      <StudioCockpit
        pageId="full-car"
        title="Full Car"
        subtitle="7-DOF pitch, roll, heave · LTI state-space"
        methodLabel="7-DOF"
        status={{
          label: verdict.label ?? (hasResults ? "Run" : "Not run"),
          tone: verdict.status === "VERIFIED" ? "ok" : verdict.status === "FAILED" ? "bad" : verdict.status === "NOT_RUN" ? "idle" : "warn",
        }}
        numbers={[
          { id: "fcar.number.heave_fn", label: "Heave ƒₙ", value: fcNum((r as any)?.f_n_heave, 2), unit: "Hz" },
          { id: "fcar.number.roll_fn", label: "Roll ƒₙ", value: fcNum((r as any)?.f_n_roll, 2), unit: "Hz" },
          { id: "fcar.number.pitch_fn", label: "Pitch ƒₙ", value: fcNum((r as any)?.f_n_pitch, 2), unit: "Hz" },
          { id: "fcar.number.rms_heave_accel", label: "RMS heave accel", value: fcNum((r as any)?.rms_heave_accel, 3), unit: "m/s²" },
        ]}
        primaryAction={{ label: "Run Solver", onClick: () => runSimulation(), loading: isRunning }}
        onUndo={canUndo ? undo : undefined}
        onRedo={canRedo ? redo : undefined}
        onReset={reset}
        onSave={saveProfile}
        secondaryActions={
          <>
            <SimHistory storageKey="sl_sim_history_fcar" renderParams={(p) => [["Sprung mass", p.m_s], ["Ix", p.I_x], ["Iy", p.I_y], ["k_sf", p.k_sf], ["k_sr", p.k_sr], ["Speed", p.speed_kph]]} onRestore={(p) => { setParams(prev => ({ ...prev, ...p })); showToast("Restored from history", "success"); }} />
            <PDFExport captureId="sim-report" fileName={`FCar_${params.m_s}`} pinnedRows={pinnedPdfRows}
              metrics={fullCarExportMetrics(lastValidResults ?? results)}
              disabled={isRunning}
              disabledReason="A solve is running. The export opens when it finishes." />
            <DataExport
              results={results}
              fileName={`FCar_${params.m_s}`}
              disabled={isRunning}
              disabledReason="A solve is running. The export opens when it finishes."
              modelNote="7-DOF full-car model: sprung-mass heave, roll and pitch plus four unsprung masses. Eigenvalues belong to the coupled 7-DOF system."
            />
            <NextStepLink />
          </>
        }
        leftCards={
          <>
            <VerdictRail
              status={verdict.status}
              statusLabel={verdict.label}
              heroes={[
                { label: "Heave ƒₙ", value: hasResults ? (r as any)?.f_n_heave : null, unit: "Hz", decimals: 2 },
                { label: "Roll ƒₙ", value: hasResults ? (r as any)?.f_n_roll : null, unit: "Hz", decimals: 2 },
                { label: "Pitch ƒₙ", value: hasResults ? (r as any)?.f_n_pitch : null, unit: "Hz", decimals: 2 },
              ]}
              solverVersion={(r as any)?.solver_version}
              runId={(r as any)?.run_id}
              inputSha256={(r as any)?.input_sha256}
            />
            <StudioCard title="Test conditions" testId="fcar-test-conditions">
              <dl className="space-y-1 text-xs">
                <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Speed</dt><dd className="font-mono text-gray-100">{params.speed_kph} km/h</dd></div>
                <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Step height</dt><dd className="font-mono text-gray-100">{params.p_amp} m</dd></div>
              </dl>
            </StudioCard>
          </>
        }
        numbersColumn={{
          rows: [
            // m_s is the sprung mass only. The static corner loads on the tire-load
            // instrument add the unsprung masses, so the panel states both numbers.
            { label: "Sprung mass", value: String(params.m_s), unit: "kg" },
            { label: "Total mass (incl. unsprung)", value: String(fullCarTotalMassKg(params)), unit: "kg" },
            { label: "Roll inertia Ix", value: String(params.I_x), unit: "kg·m²" },
            { label: "Pitch inertia Iy", value: String(params.I_y), unit: "kg·m²" },
            { label: "Wheelbase", value: String(params.L), unit: "m" },
            { label: "Weight dist (F)", value: String(params.weight_dist), unit: "%" },
            { label: "Front spring (per corner)", value: String(params.k_sf), unit: "N/m" },
            { label: "Rear spring (per corner)", value: String(params.k_sr), unit: "N/m" },
            { label: "Front damping (per corner)", value: String(params.c_f), unit: "N·s/m" },
            { label: "Rear damping (per corner)", value: String(params.c_r), unit: "N·s/m" },
            { label: "Speed", value: String(params.speed_kph), unit: "km/h" },
            { label: "Step height", value: String(params.p_amp), unit: "m" },
          ],
          allInputs: (
            <div className="space-y-4">
          <div className="p-4 space-y-5">
            <div className="space-y-1.5">
              <label htmlFor="full-car-preset-select" className="text-xs font-bold uppercase tracking-wider text-gray-400 block">
                7-DOF Full-Car Presets
              </label>
              <select
                id="full-car-preset-select"
                defaultValue="sports_saloon"
                onChange={(e) => {
                  const found = FULL_CAR_PRESETS.find((p) => p.id === e.target.value);
                  if (found) {
                    setParams({ ...found.params });
                    for (const key of FULL_CAR_KEYS) {
                      fieldOrigin.markAssumed(key, `example preset "${found.name}" in app/full-car/page.tsx`);
                    }
                    showToast(`Loaded 7-DOF preset: ${found.name}`, "success");
                  }
                }}
                className="w-full bg-[#0d0d0f] border border-[#252525] rounded-lg px-2.5 py-1.5 text-xs font-medium text-white focus:outline-none focus:border-signal/60"
              >
                {FULL_CAR_PRESETS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.category})
                  </option>
                ))}
              </select>
            </div>
            <ParamSection title="Inertia">
              <ParameterInput label={FULL_CAR_MASS_INPUT_LABEL} val={params.m_s} unit="kg" min={1} {...paramProps("m_s")} />
              <p className="text-xs text-gray-500 -mt-2" data-testid="fcar-total-mass-note">{fullCarMassNote(params)}</p>
              <ParameterInput label="Roll Inertia Ix" val={params.I_x} unit="kg·m²" min={1} {...paramProps("I_x")} />
              <ParameterInput label="Pitch Inertia Iy" val={params.I_y} unit="kg·m²" min={1} {...paramProps("I_y")} />
              <ParameterInput label="Wheelbase L" val={params.L} unit="m" step={0.1} min={0.1} {...paramProps("L")} />
              <ParameterInput label="Weight Dist (F)" val={params.weight_dist} unit="%" step={1} min={10} {...paramProps("weight_dist")} />
            </ParamSection>
            <ParamSection title="Front Axle">
              <p className="text-xs text-gray-400" data-testid="full-car-basis-note">{FULL_CAR_BASIS_NOTE}</p>
              <ParameterInput label={fullCarCornerLabel("Unsprung Mass")} val={params.m_uf} unit="kg" {...paramProps("m_uf")} />
              <ParameterInput label={fullCarSpringRateLabel("Front")} val={params.k_sf} unit="N/m" step={500} {...paramProps("k_sf")} />
              <ParameterInput label={fullCarCornerLabel("Damping")} val={params.c_f} unit="N·s/m" step={50} {...paramProps("c_f")} />
              <ParameterInput label={fullCarArbLabel("Front")} val={params.k_arb_f} unit={ARB_WHEEL_RATE_UNIT} step={100} {...paramProps("k_arb_f")} />
              <ParameterInput label="Track Width" val={params.tw_f} unit="m" step={0.05} {...paramProps("tw_f")} />
            </ParamSection>
            <ParamSection title="Rear Axle">
              <ParameterInput label={fullCarCornerLabel("Unsprung Mass")} val={params.m_ur} unit="kg" {...paramProps("m_ur")} />
              <ParameterInput label={fullCarSpringRateLabel("Rear")} val={params.k_sr} unit="N/m" step={500} {...paramProps("k_sr")} />
              <ParameterInput label={fullCarCornerLabel("Damping")} val={params.c_r} unit="N·s/m" step={50} {...paramProps("c_r")} />
              <ParameterInput label={fullCarArbLabel("Rear")} val={params.k_arb_r} unit={ARB_WHEEL_RATE_UNIT} step={100} {...paramProps("k_arb_r")} />
              <ParameterInput label="Track Width" val={params.tw_r} unit="m" step={0.05} {...paramProps("tw_r")} />
            </ParamSection>
            <ParamSection title="Environment">
              <ParameterInput label="Speed" val={params.speed_kph} unit="km/h" step={1} min={0} {...paramProps("speed_kph")} />
              <ParameterInput label="Step Height" val={params.p_amp} unit="m" step={0.01} {...paramProps("p_amp")} />
            </ParamSection>
          </div>
            </div>
          ),
        }}
        footer={{
          build: (hasResults ? (results as any)?.solver_version : null) ?? null,
          inputHash: (hasResults ? (results as any)?.input_sha256 : null) ?? null,
          acceptance: verdict.label ?? (hasResults ? "run" : "not run"),
        }}
        mode={layers.mode}
        onModeChange={layers.setMode}
        pinned={layers.pinned}
        onPin={layers.pin}
        inventory={FCAR_INVENTORY}
      >
        <div className="flex-1 flex flex-col gap-3 min-w-0 overflow-hidden">
          {!results && !isRunning && (
            <div className="flex-1 bg-[#111113] border border-[#1e1e1e] rounded-xl flex flex-col items-center justify-center gap-4">
              <div className="w-16 h-16 rounded-2xl bg-signal/5 border border-signal/15 flex items-center justify-center"><Activity size={32} strokeWidth={1} className="text-signal/60" /></div>
              <div className="text-center"><p className="text-sm font-semibold text-gray-400 mb-1">Configure parameters and click <span className="text-signal">Run Solver</span></p><p className="text-xs text-gray-400">7-DOF full car · LTI State-Space · Pitch & Roll</p></div>
            </div>
          )}

          {isRunning && (
            <div className="flex-1 bg-[#111113] border border-[#1e1e1e] rounded-xl flex flex-col items-center justify-center gap-4">
              <div className="w-10 h-10 border-2 border-signal/20 border-t-signal rounded-full animate-spin" />
              <div className="text-center">
                <p className="text-sm font-medium text-gray-300 mb-1" role="status" aria-live="polite" data-testid="solve-progress">
                  {solveProgressText(solveStage, solveElapsed)}
                </p>
                {solveNote && (
                  <p className="text-xs text-gray-400 max-w-xs mx-auto leading-relaxed" data-testid="solve-progress-note">
                    {solveNote}
                  </p>
                )}
              </div>
            </div>
          )}

          {/* Error: only show centered if no prior results */}
          {!hasResults && (results?.error || simError) && (
            <div role="alert" aria-live="assertive" className="flex-1 bg-[#111113] border border-red-900/30 rounded-xl flex flex-col items-center justify-center gap-3 p-4">
              {isSessionFailure ? (
                <SessionEndedNotice problem={simError ?? results} className="w-full max-w-md" />
              ) : (
                <>
                  <AlertTriangle size={44} className="text-red-500 opacity-60" /><p className="text-sm font-semibold text-red-400">Simulation Error</p>
                  <pre className="text-xs text-red-400 max-w-sm text-center font-mono bg-red-950/30 px-4 py-2 rounded-lg border border-red-900/20 whitespace-pre-wrap">{asProblem(simError ?? results)?.message}</pre>
                </>
              )}
            </div>
          )}

          {hasResults && r && (
            <div id="sim-report" className="flex flex-col gap-3 flex-1 overflow-hidden">
              {/* Floating Non-Destructive Error HUD */}
              {simError && isSessionFailure && (
                <SessionEndedNotice problem={simError} className="shrink-0" />
              )}
              {simError && !isSessionFailure && (
                <div role="alert" className="bg-red-950/50 border border-red-800/70 rounded-xl p-3 flex items-center justify-between gap-3 text-xs text-red-300 shadow-xl shrink-0 animate-in slide-in-from-top-1">
                  <div className="flex items-center gap-2">
                    <AlertTriangle size={15} className="text-red-400 shrink-0" />
                    <div>
                      <span className="font-bold text-red-300">Last solve failed:</span> {asProblem(simError)?.message}.
                      <span className="text-gray-400 ml-1.5 text-xs">(Preserving previous valid curves)</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSimError(null)}
                    aria-label="Dismiss error"
                    className="text-gray-400 hover:text-white text-xs px-2.5 py-1 rounded bg-black/50 border border-white/10 hover:bg-black/80 transition-colors"
                  >
                    Dismiss
                  </button>
                </div>
              )}

              {/* Model Domain Validity */}
              <ModelValidity report={validity} />

              <ComparePanel current={r as unknown as React.ComponentProps<typeof ComparePanel>["current"]} />

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 shrink-0">
                <KPICard label="Elastic Roll" value={r.roll_stiffness_dist} unit="% K_φ,f" status={r.roll_stiffness_dist >= 55 ? "good" : "warn"} />
                {hasLateral && <KPICard label="Dynamic LLTD" value={(maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[])) > 0 ? (maxOf(r.lateral_load_transfer_f as number[]) / (maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[]))) * 100 : 50} unit="% ΔFz,f" status="neutral" />}
                <KPICard label="RMS Pitch" value={r.rms_pitch_accel} unit="rad/s²" status="neutral" />
                <KPICard label="RMS Roll" value={r.rms_roll_accel} unit="rad/s²" status="neutral" />
                {hasLateral && <KPICard label="LLT Front" value={maxOf(r.lateral_load_transfer_f as number[])} unit="N" status="neutral" />}
              </div>

              {/* Wave 11 item 2: say where roll and load transfer come from. */}
              <p className="text-xs leading-relaxed text-gray-500" data-testid="lateral-g-model-note">
                {hasLateral
                  ? "Ride-and-attitude model: roll and load transfer are computed from the lateral g applied in this run, not solved."
                  : "No lateral acceleration is applied in this run, so lateral load transfer is not reported. Elastic roll distribution below comes from the setup alone."}
              </p>

              <div className="flex flex-wrap gap-1.5 shrink-0" role="tablist" aria-label="Full-car simulation views">
                {TABS.map((tab, i) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.label}
                      role="tab"
                      aria-selected={activeTab === i}
                      onClick={() => setActiveTab(i)}
                      className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                        activeTab === i
                          ? "bg-signal text-carbon border border-signal"
                          : "bg-[#111113] border border-[#1e1e1e] text-gray-400 hover:text-white hover:border-[#2a2a2a]"
                      }`}
                    >
                      <Icon size={12} aria-hidden="true" /> {tab.label}
                    </button>
                  );
                })}
              </div>

              <div className="flex-1 bg-[#111113] border border-[#1e1e1e] rounded-xl overflow-hidden min-h-0">
                {/* ── TAB 0: FOOTPRINTS & ATTITUDE (Primary View) ── */}
                {(() => {
                  const n = Array.isArray(r.time) ? r.time.length : 0;
                  const idx = Math.min(scrubIdx, Math.max(0, n - 1));
                  const lp = runLoadParamsRef.current;
                  return (
                    <section
                      id="panel-fcar.panel.footprints"
                      data-testid="fcar-panel-footprints"
                      data-panel-state={visibility.shown.includes("fcar.panel.footprints") ? "shown" : "hidden"}
                      className={`${panelClassName(visibility, "fcar.panel.footprints")} h-full min-h-0`}
                    >
                    <div className="h-full overflow-y-auto p-4 flex flex-col gap-4" data-testid="footprints-attitude-tab">
                      <label className="text-xs text-[#8a909a] flex items-center gap-3">
                        Time
                        <input type="range" min={0} max={Math.max(0, n - 1)} value={idx} onChange={(e) => setScrubIdx(Number(e.target.value))} aria-label="Scrub time index" className="flex-1 accent-[#C8F04B]" />
                        <span className="font-mono text-[#cfd3da]">{Array.isArray(r.time) && typeof r.time[idx] === "number" ? `${r.time[idx].toFixed(3)} s` : "n/a"}</span>
                      </label>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                        <div className="hidden lg:block">
                          {lp ? <FourFootprintsSVG result={r as any} params={lp} index={idx} /> : <EmptyState kind="unavailable" reason="Tire loads need a run in this session." />}
                        </div>
                        <AttitudeModel3D result={r as any} index={idx} loadParams={lp} />
                      </div>
                    </div>
                    </section>
                  );
                })()}

                {/* ── TAB 1: TIME DOMAIN ── */}

                {(
                  <section
                    id="panel-fcar.panel.time_domain"
                    data-testid="fcar-panel-time_domain"
                    data-panel-state={visibility.shown.includes("fcar.panel.time_domain") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "fcar.panel.time_domain")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[350px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                    <PlotBox>
                      <Plot
                        data={[
                          { x: r.time, y: r.z_s?.map((v: number) => v * 1000), type: "scatter", mode: "lines", name: "CG Heave z_s", line: { color: "#C8F04B", width: 2 } },
                          { x: r.time, y: r.z_ufl?.map((v: number) => v * 1000), type: "scatter", mode: "lines", name: "FL Wheel", line: { color: "#E5E7EB", width: 1 } },
                          { x: r.time, y: r.z_url?.map((v: number) => v * 1000), type: "scatter", mode: "lines", name: "RL Wheel", line: { color: "#9CA3AF", width: 1 } },
                        ]}
                        layout={darkLayout({ title: { text: "Vertical Displacements", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Displacement (mm)", font: { color: "#94A3B8", size: 10 } } } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                    <PlotBox>
                      <Plot
                        data={[ 
                          { x: r.time, y: r.theta?.map((v: number) => v * 180 / Math.PI), type: "scatter", mode: "lines", name: "Pitch Angle θ", line: { color: "#C8F04B", width: 2 } },
                          { x: r.time, y: r.phi?.map((v: number) => v * 180 / Math.PI), type: "scatter", mode: "lines", name: "Roll Angle φ", line: { color: "#E5E7EB", width: 2 } } 
                        ]}
                        layout={darkLayout({ title: { text: "Attitude Angles", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Angle (°)", font: { color: "#94A3B8", size: 10 } } } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                    <PlotBox>
                      <Plot
                        data={[ { x: r.time, y: r.ddz_s, type: "scatter", mode: "lines", name: "Heave Accel z̈_s", line: { color: "#C8F04B", width: 2 }, fill: "tozeroy", fillcolor: "rgba(200,240,75,0.06)" } ]}
                        layout={darkLayout({ title: { text: "Heave Acceleration", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Acceleration (m/s²)", font: { color: "#94A3B8", size: 10 } } } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                    <PlotBox>
                      <Plot
                        data={[
                          { x: r.time, y: r.ddtheta, type: "scatter", mode: "lines", name: "Pitch Accel", line: { color: "#C8F04B", width: 1.5 } },
                          { x: r.time, y: r.ddphi, type: "scatter", mode: "lines", name: "Roll Accel", line: { color: "#E5E7EB", width: 1.5 } }
                        ]}
                        layout={darkLayout({ title: { text: "Angular Accelerations", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Accel (rad/s²)", font: { color: "#94A3B8", size: 10 } } } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* ── TAB 2: PITCH & ROLL ── */}

                {(
                  <section
                    id="panel-fcar.panel.pitch_roll"
                    data-testid="fcar-panel-pitch_roll"
                    data-panel-state={visibility.shown.includes("fcar.panel.pitch_roll") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "fcar.panel.pitch_roll")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[350px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                    <PlotBox>
                      {(() => {
                        const rollAmpDeg = Array.isArray(r.phi)
                          ? (r.phi as number[]).reduce((m: number, v: number) => Math.max(m, Math.abs(v * 180 / Math.PI)), 0)
                          : 0;
                        return rollAmpDeg < 1e-6 ? (
                          <div className="h-full p-5 flex flex-col justify-center gap-4" data-testid="no-roll-pitch-space">
                            <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">Roll vs Pitch Space</p>
                            <p className="text-sm text-gray-300">Roll angle is numerically zero in this run, so there is no roll-pitch coupling to plot.</p>
                          </div>
                        ) : (
                          <Plot
                            data={[ { x: r.phi?.map((v: number) => v * 180 / Math.PI), y: r.theta?.map((v: number) => v * 180 / Math.PI), type: "scatter", mode: "lines", name: "Coupling", line: { color: "#C8F04B", width: 1.5 } } ]}
                            layout={darkLayout({ title: { text: "Roll vs Pitch Space", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Roll φ (°)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Pitch θ (°)", font: { color: "#94A3B8", size: 10 } } } })}
                            useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                          />
                        );
                      })()}
                    </PlotBox>
                    <PlotBox>
                      <Plot
                        data={[ { x: r.theta?.map((v: number) => v * 180 / Math.PI), y: r.dtheta?.map((v: number) => v * 180 / Math.PI), type: "scatter", mode: "lines", name: "Pitch Phase", line: { color: "#C8F04B", width: 1.5 } } ]}
                        layout={darkLayout({ title: { text: "Pitch Phase Portrait", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "θ (°)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "θ̇ (°/s)", font: { color: "#94A3B8", size: 10 } } } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                    <PlotBox>
                      {(() => {
                        const rollAmpDeg = Array.isArray(r.phi)
                          ? (r.phi as number[]).reduce((m: number, v: number) => Math.max(m, Math.abs(v * 180 / Math.PI)), 0)
                          : 0;
                        return rollAmpDeg < 1e-6 ? (
                          <div className="h-full p-5 flex flex-col justify-center gap-4" data-testid="no-roll-phase">
                            <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">Roll Phase Portrait</p>
                            <p className="text-sm text-gray-300">Roll angle is numerically zero in this run, so there is no roll motion to plot.</p>
                          </div>
                        ) : (
                          <Plot
                            data={[ { x: r.phi?.map((v: number) => v * 180 / Math.PI), y: r.dphi?.map((v: number) => v * 180 / Math.PI), type: "scatter", mode: "lines", name: "Roll Phase", line: { color: "#E5E7EB", width: 1.5 } } ]}
                            layout={darkLayout({ title: { text: "Roll Phase Portrait", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "φ (°)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "φ̇ (°/s)", font: { color: "#94A3B8", size: 10 } } } })}
                            useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: true }}
                          />
                        );
                      })()}
                    </PlotBox>
                    <PlotBox>
                      <div className="h-full p-5 flex flex-col justify-center gap-4">
                        <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">Roll Characteristics</p>
                        <div className="space-y-3 font-mono text-xs">
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Elastic Roll Dist. (K_φ,f / K_φ,tot)</span><span className="text-signal">{r.roll_stiffness_dist.toFixed(1)}% Front</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Dynamic LLTD (ΔFz,f / ΔFz,tot)</span><span className="text-signal font-bold">{((maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[])) > 0 ? (maxOf(r.lateral_load_transfer_f as number[]) / (maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[]))) * 100 : 50).toFixed(1)}% Front</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Front Track</span><span className="text-white">{params.tw_f} m</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Rear Track</span><span className="text-white">{params.tw_r} m</span></div>
                        </div>
                      </div>
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* ── TAB 3: LOAD TRANSFER ── */}

                {(
                  <section
                    id="panel-fcar.panel.load_transfer"
                    data-testid="fcar-panel-load_transfer"
                    data-panel-state={visibility.shown.includes("fcar.panel.load_transfer") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "fcar.panel.load_transfer")} h-full min-h-0`}
                  >
                  {!hasLateral ? (
                  <div className="h-full p-5 flex flex-col justify-center gap-4" data-testid="no-lateral-load">
                    <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">Load Transfer Summary</p>
                    <p className="text-sm text-gray-300">No lateral acceleration is applied in this run, so there is no lateral load transfer to report.</p>
                    <div className="space-y-3 font-mono text-xs">
                      <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Elastic Roll Dist. (K_φ,f / K_φ,tot)</span><span className="text-signal">{r.roll_stiffness_dist.toFixed(1)}% Front</span></div>
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 auto-rows-[400px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                    <PlotBox>
                      <Plot
                        data={[
                          { x: r.time, y: r.lateral_load_transfer_f, type: "scatter", mode: "lines", name: "Front LLT", line: { color: "#C8F04B", width: 2 } },
                          { x: r.time, y: r.lateral_load_transfer_r, type: "scatter", mode: "lines", name: "Rear LLT", line: { color: "#E5E7EB", width: 2 } }
                        ]}
                        layout={darkLayout({ title: { text: "Lateral Load Transfer (ΔFz)", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } }, yaxis: { ...DARK_BASE.yaxis, title: { text: "Load Transfer (N)", font: { color: "#94A3B8", size: 10 } } } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: false }}
                      />
                    </PlotBox>
                    <PlotBox>
                      <div className="h-full p-5 flex flex-col justify-center gap-4">
                        <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">Load Transfer Summary</p>
                        <div className="space-y-3 font-mono text-xs">
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Max Front LLT (ΔFz,f)</span><span className="text-signal">{maxOf(r.lateral_load_transfer_f as number[]).toFixed(0)} N</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Max Rear LLT (ΔFz,r)</span><span className="text-gray-200">{maxOf(r.lateral_load_transfer_r as number[]).toFixed(0)} N</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Total Dynamic LLT (ΔFz,tot)</span><span className="text-white">{(maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[])).toFixed(0)} N</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Dynamic LLTD (ΔFz,f / ΔFz,tot)</span><span className="text-signal font-bold">{((maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[])) > 0 ? (maxOf(r.lateral_load_transfer_f as number[]) / (maxOf(r.lateral_load_transfer_f as number[]) + maxOf(r.lateral_load_transfer_r as number[]))) * 100 : 50).toFixed(1)}% Front</span></div>
                          <div className="flex justify-between items-center border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Elastic Roll Dist. (K_φ,f / K_φ,tot)</span><span className="text-signal">{r.roll_stiffness_dist.toFixed(1)}% Front</span></div>
                        </div>
                      </div>
                    </PlotBox>
                  </div>
                  )}
                  </section>
                )}

                {/* ── TAB 4: PSD ANALYSIS ── */}

                {psdRoll && (
                  <section
                    id="panel-fcar.panel.psd_analysis"
                    data-testid="fcar-panel-psd_analysis"
                    data-panel-state={visibility.shown.includes("fcar.panel.psd_analysis") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "fcar.panel.psd_analysis")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-1 grid-rows-1 h-full gap-px bg-[#181818]">
                    <PlotBox>
                      <Plot
                        data={[ { x: psdRoll.freqs, y: psdRoll.psd, type: "scatter", mode: "lines", name: "PSD Roll", fill: "tozeroy", fillcolor: "rgba(229,231,235,0.08)", line: { color: "#9CA3AF", width: 2 } } ]}
                        layout={darkLayout({ title: { text: "PSD — Roll Acceleration", font: { color: "#888", size: 11 } }, xaxis: { ...DARK_BASE.xaxis, title: { text: "Frequency (Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log", range: [Math.log10(0.1), Math.log10(50)] }, yaxis: { ...DARK_BASE.yaxis, title: { text: "PSD ((rad/s²)²/Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log" } })}
                        useResizeHandler style={{ width: "100%", height: "100%" }} config={{ responsive: true, displayModeBar: false }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}
              </div>
            </div>
          )}
          {hasResults && r && <LedgerDock rows={ledgerRows} caption="Full-car ledger" onPinnedChange={handlePinned} />}
        </div>
        <PanelChips
          panels={FCAR_PANELS}
          activeId={PANEL_FOR_TAB[activeTab]}
          pinned={layers.pinned}
          onShow={(id) => {
            const index = PANEL_FOR_TAB.indexOf(id);
            if (index >= 0) setActiveTab(index);
          }}
          onPin={layers.pin}
          variant="in-card"
        />
      </StudioCockpit>
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="h-full flex items-center justify-center text-zinc-300 text-sm">Loading simulation environment…</div>}>
      <PlanGate required="PRO" feature="Full-Car (7-DOF) Multi-Body Solver">
        <FullCarDashboard />
      </PlanGate>
    </Suspense>
  );
}

