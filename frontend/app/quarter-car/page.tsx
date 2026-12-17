// TypeScript type safety fully enabled — @ts-nocheck removed (was CRIT-05)

"use client";
import SolverBadge from "../../components/SolverBadge";
import { useState, useEffect, useRef, Suspense, useMemo, useCallback } from "react";
import dynamic from "next/dynamic";
import { useSearchParams } from "next/navigation";
import { Play, Settings2, AlertTriangle,
  Activity, Save, Sparkles, X, TrendingUp, BarChart3,
  Zap, GitBranch, Crosshair, RefreshCw,
} from "lucide-react";
import { apiFetch } from "../../lib/api";
import { formatApiError } from "../../lib/api_client";
import { problemFromResponse } from "../../lib/apiProblem";
import { decideProfileLoad } from "../../lib/profileLoad";
import { AUTO_TUNE_ENDPOINT } from "../../lib/optimizerEndpoints";
import { stateSpaceRows } from "../../lib/v2/stateSpaceRows";
import PDFExport, { type PinnedLedgerRow } from "../../components/PDFExport";
import { quarterCarExportMetrics } from "../../lib/exportMetrics";
import { formatSimulationToast } from "../../lib/reportHonesty";
import DamperScope from "../../components/v2/instruments/DamperScope";
import type { LedgerRow } from "../../components/v2/instruments/LedgerTable";
import { quarterCarLedgerRows } from "../../lib/v2/ledgers";
import StudioCockpit from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import PanelChips from "../../components/studio/PanelChips";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { QCAR_INVENTORY, QCAR_PANELS } from "./inventory";
import VerdictRail from "../../components/v2/VerdictRail";
import LedgerDock from "../../components/v2/instruments/LedgerDock";
import { verdictStatus } from "../../lib/v2/status";
import { toPinnedPdfRows } from "../../lib/v2/ledgers";

import TrustBadge from "../../components/TrustBadge";
import NextStepLink from "../../components/NextStepLink";
import DataExport from "../../components/DataExport";
import VehiclePresets from "../../components/VehiclePresets";
import TraceManager, { Trace } from "../../components/TraceManager";
import {
  bDisp, bVel, bAccel, bTravel, bTrans, bBodeMag, bBodePhase, bDynLoad,
  bForces, bFV, bFx, bPower, bPhaseS, bPhaseU, bComfortTravel, bPSD
} from "../../components/plotHelpers";
import SimHistory, { saveSimulationToHistory } from "../../components/SimHistory";
import PlanGate from "../../components/PlanGate";
import DamperLUTInput from "../../components/DamperLUTInput";
import RoadProfileUpload from "../../components/RoadProfileUpload";
import { useAuth } from "../../contexts/AuthContext";
import SuspensionRig3D from "../../components/SuspensionRig3D";
import KPIRibbon from "../../components/quarter-car/KPIRibbon";
import SetupScoreBadge from "../../components/SetupScoreBadge";
import { ParamSection, ParameterInput } from "../../components/sim/ParameterControls";
import { dampingBasisHint, dampingBasisTitle, wheelDampingNPerM } from "../../lib/quarterCarBasis";
import { springRateLabel } from "../../lib/springRateAxis";
import { useFieldProvenance } from "../../hooks/useFieldProvenance";
import {
  createHistory,
  currentValue,
  pushHistory,
  redoHistory,
  undoHistory,
  type ParamsHistory,
} from "../../lib/paramsHistory";
import { DEFAULT_QCAR_PARAMS, QCAR_DEFAULT_ORIGIN_REASON, QCAR_OUTPUT_ORIGIN_REASON, type QCarParams } from "../../lib/qcarParams";
import { useQuarterCarSimulation } from "../../hooks/useQuarterCarSimulation";
import { useClearEndedSession } from "../../hooks/useClearEndedSession";
import SmartInsights from "../../components/SmartInsights";
import SensitivityTornado from "../../components/SensitivityTornado";
import ModelValidity, { ValidityReport, resolveValidityTier } from "../../components/ModelValidity";
import EngineeringDecisionCard from "../../components/sim/EngineeringDecisionCard";
import EngineeringErrorDisplay from "../../components/sim/EngineeringErrorDisplay";
import { SyncChartProvider, useSyncChart } from "../../components/sim/SyncChartContext";
import { Brain, FlaskConical, Loader2 } from "lucide-react";

import Plot from "../../components/sim/Plot";
import KPICard from "../../components/sim/KPICard";
import PlotBox from "../../components/sim/PlotBox";
import { darkLayout, DARK_BASE } from "../../components/sim/theme";
import { promptModal, alertModal } from "../../components/sim/ModalHost";
import PlotTabs, { type PlotTabDef } from "../../components/sim/PlotTabs";
import { maxOf, minOf } from "../../lib/array";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");

const ROAD_PROFILES = [
  { label: "Step Input",              value: "step"    },
  { label: "Pothole",                 value: "pothole" },
  { label: "Sine Wave",               value: "sine"    },
  { label: "Multi-Harmonic Random",   value: "random"  },
  { label: "Impulse",                 value: "impulse" },
  { label: "ISO 8608 Stochastic",     value: "iso8608" },
];

const ISO_CLASSES = ["A", "B", "C", "D", "E", "F", "G", "H"] as const;
type IsoClass = typeof ISO_CLASSES[number];

const TABS: PlotTabDef[] = [
  { label: "Time Domain",       icon: TrendingUp  },
  { label: "Bode / FRF",        icon: BarChart3   },
  { label: "Forces & Energy",   icon: Zap         },
  { label: "Phase Space",       icon: GitBranch   },
  { label: "PSD Analysis",      icon: Crosshair   },
  { label: "Smart Insights",    icon: Brain       },
  { label: "Sensitivity",       icon: FlaskConical },
];

/**
 * Tab index -> panel id. The ids live in ./inventory so the checklist the tests run and the
 * sections this page mounts cannot drift apart.
 */
const PANEL_FOR_TAB: string[] = [
  "qcar.panel.time_domain",
  "qcar.panel.bode_frf",
  "qcar.panel.forces_energy",
  "qcar.panel.phase_space",
  "qcar.panel.psd_analysis",
  "qcar.panel.smart_insights",
  "qcar.panel.sensitivity",
];

// ──────── Plotly dark-theme base ───────────
type SimResult = 
  | { error: true; message: string; detail?: string }
  | { error?: false; time: number[]; z_s: number[]; z_u: number[]; dz_s: number[]; dz_u: number[]; f_n_s: number; zeta_s: number | null; [key: string]: any };

// ————————————————— Types ————————————————————————————————————————————————————————
type Status = "good" | "warn" | "bad" | "neutral";
type Toast  = { msg: string; type: "success" | "error" | "info" };
/** The quarter-car inputs that carry a provenance badge. */
/** k_s is the rate at the spring seat; the page multiplies it by MR^2 to show the wheel
 *  rate two rows below, so the label says which one the input takes. */
export const QUARTER_CAR_SPRING_RATE_LABEL = springRateLabel("seat");

type QCarNumberKey = "m_s" | "m_u" | "k_s" | "c" | "k_t" | "MR";

// ————————————————— KPI helpers —————————————————————————————————————————————————
function getTXStatus(tx: number): Status {
  if (tx < 2.0) return "good";
  if (tx < 3.5) return "warn";
  return "bad";
}

// ————————————————— Sub-components —————————————————————————————————————————————

// ————————————————— Plot wrappers —————————————————————————————————————————————
// ————————————————— Main dashboard —————————————————————————————————————————————
function QuarterCarDashboard() {
  const searchParams = useSearchParams();
  const { authHeader, fetchWithAuth } = useAuth();

  const [isSaving,  setIsSaving]  = useState<boolean>(false);
  const [isTuning,  setIsTuning]  = useState<boolean>(false);
  const [traces,    setTraces]    = useState<Trace[]>([]);
  const [deltaMode, setDeltaMode] = useState<boolean>(false);
  const [activeTab, setActiveTab] = useState<number>(0);
  const layers = useStudioLayers("quarter-car");
  // Every panel stays mounted: the mode only decides which one carries the hidden class, so a
  // solved run, a scroll position and the trace manager survive the Compact/Full toggle.
  const visibility = panelVisibility(layers.mode, QCAR_PANELS, layers.pinned, PANEL_FOR_TAB[activeTab]);
  const [toast,     setToast]     = useState<Toast | null>(null);
  const [autoRun, setAutoRun] = useState(false);
  const [customRoad, setCustomRoad] = useState<{
    time: number[];
    displacement: number[];
    duration: number;
    sampleRate: number;
    pointCount: number;
    fileName: string;
  } | null>(null);

  const showToast = (msg: string, type: Toast["type"]) => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3500);
  };

  // P1-ARCH-01: simulation domain logic lives in the hook
  const {
    isRunning, setIsRunning,
    loadingStage,
    cancelSimulation,
    retrySimulation,
    retryCount,
    results, setResults,
    simError, setSimError,
    validity,
    simParams,
    params, setParams,
    validateParams,
    buildPayload,
    runSimulation,
  } = useQuarterCarSimulation({ authHeader, showToast, autoRun });

  // A session that comes back answers the ended-session state on screen now, not at the
  // next completed run: the chip and the card were still reading SESSION ENDED after a
  // successful sign-in that had already closed the dialog.
  useClearEndedSession(simError, () => setSimError(null));
  // Where each editable number came from. Every input starts as the built-in
  // example car; typing a value makes it yours, and loading a preset says which
  // preset by name. Nothing here is labelled MEASURED, because nothing on this
  // page is a measurement.
  const fieldOrigin = useFieldProvenance(QCAR_DEFAULT_ORIGIN_REASON);
  // What the fields show while they are being typed. ParameterInput commits on blur or
  // Enter, so the Derived block below used to trail one edit behind the screen: type a
  // new spring rate and the wheel rate still read the old one until the next field was
  // left. The typed value is held here for display only; params, and every request
  // built from it, keep the committed value, so no keystroke can spend a run.
  const [typed, setTyped] = useState<Partial<Record<QCarNumberKey, number>>>({});
  const paramProps = (key: QCarNumberKey) => ({
    provenance: fieldOrigin.origin(key).kind,
    provenanceReason: fieldOrigin.origin(key).reason,
    onPreview: (v: number) => setTyped((prev) => ({ ...prev, [key]: v })),
    onChange: (v: number) => {
      fieldOrigin.markEdited(key);
      setTyped((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
      setParams((prev) => ({ ...prev, [key]: v } as QCarParams));
    },
  });

  // The numbers on screen, for the Derived block only: the committed car with anything
  // currently typed laid over it, ignoring a field left empty mid-edit.
  const shownParams: QCarParams = useMemo(() => {
    const overlay: Partial<QCarParams> = {};
    (Object.keys(typed) as QCarNumberKey[]).forEach((key) => {
      const v = typed[key];
      if (typeof v === "number" && Number.isFinite(v)) (overlay as Record<string, number>)[key] = v;
    });
    return { ...params, ...overlay };
  }, [params, typed]);

  // Undo and redo over the committed car. The shell's buttons were disabled on this page
  // because nothing was behind them.
  // Save must write the car the fields show, not the one captured when the button was
  // rendered: a click lands after the input's blur, and the handler that ran was made
  // before that commit.
  const paramsRef = useRef<QCarParams>(params);
  paramsRef.current = params;

  const histRef = useRef<ParamsHistory<QCarParams>>(createHistory(params));
  const applyingHistory = useRef(false);
  useEffect(() => {
    if (applyingHistory.current) {
      applyingHistory.current = false;
      return;
    }
    histRef.current = pushHistory(histRef.current, params);
  }, [params]);

  const applyHistory = (next: ParamsHistory<QCarParams>) => {
    if (next === histRef.current) return;
    histRef.current = next;
    applyingHistory.current = true;
    setParams(currentValue(next));
  };
  const undoParams = () => applyHistory(undoHistory(histRef.current));
  const redoParams = () => applyHistory(redoHistory(histRef.current));

  const { cursorTime, setTelemetryCursor } = useSyncChart();
  const cursorShape = useMemo(() => {
    if (cursorTime === null) return [];
    return [
      {
        type: "line" as const,
        x0: cursorTime,
        x1: cursorTime,
        y0: 0,
        y1: 1,
        yref: "paper" as const,
        line: { color: "#C8F04B", width: 1.5, dash: "dot" as const },
      },
    ];
  }, [cursorTime]);

  const onTimePlotHover = (ev: any) => {
    const pt = ev.points?.[0];
    if (pt && typeof pt.x === "number") {
      let phase = "Steady Equilibrium";
      if (pt.x < 0.1) phase = "Pre-Excitation";
      else if (pt.x < 0.5) phase = "Curb Strike / Bump Transient";
      else if (pt.x < 1.2) phase = "Rebound Oscillation";
      else if (pt.x < 2.5) phase = "Damper Dissipation Phase";
      setTelemetryCursor(pt.x, phase, pt.x * (params.speed_mps || 20));
    }
  };

  // MIN-07: Dismiss toast on Escape key
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => { if (e.key === "Escape") setToast(null); };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    const profileId = searchParams.get("load");
    if (!profileId) return;
    fetchWithAuth(`/api/v1/profiles/${profileId}`)
      // The reason the profile did not load, not an empty Error: the response carries it and the
      // toast has room for it.
      .then(async (r) => {
        if (!r.ok) {
          const body = await r.json().catch(() => null);
          throw new Error(problemFromResponse({ status: r.status }, body, "Could not load profile").message);
        }
        return r.json();
      })
      .then((data) => {
        // A quarter-car setup is one corner of the car. A half-car or full-car setup
        // holds a different quantity under the same field names, so it is refused
        // rather than merged.
        const verdict = decideProfileLoad("quarter-car", data);
        if (!verdict.load) {
          showToast(verdict.message, "error");
          return;
        }
        if (data.params) {
          setParams((prev) => ({ ...prev, ...data.params }));
          showToast(`Loaded "${data.name}" from Garage`, "success");
        }
      })
      .catch((err) => showToast(err?.message || "Could not load profile", "error"));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const saveProfile = async () => {
    if (isSaving) return;
    const name = await promptModal("Enter a name for this configuration:", "My Setup");
    if (!name) return;
    setIsSaving(true);
    try {
      const r = await apiFetch("/api/v1/profiles/", {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify({ name, vehicle_type: "QUARTER_CAR", params: paramsRef.current }),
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

  const [isTuneModalOpen, setIsTuneModalOpen] = useState(false);

  // Wave 11 item 3: a tuning result is a proposal, never a silent write.
  // Nothing reaches the parameters until the engineer clicks Apply.
  // Ruling two: the run's status and the point it actually evaluated are reported next to
  // the numbers, not in a toast that disappears. A toast alone is how a computed point went
  // missing; a point alone would be a number without its failure.
  const [tuneReport, setTuneReport] = useState<{
    status: "converged" | "constraint_limited" | "budget_exhausted" | "failed";
    badge: string;
    ks: number | null;
    c: number | null;
    rms: number | null;
    sagMm: number | null;
    zeta: number | null;
    note: string | null;
    dampingFloor: string | null;
    sagBand: string | null;
    damperStatement: string | null;
  } | null>(null);

  const [tuneProposal, setTuneProposal] = useState<{
    changes: { key: string; from: number; to: number }[];
    label: string;
    detail: string;
  } | null>(null);

  const applyTuneProposal = () => {
    if (!tuneProposal) return;
    const next: Record<string, number> = {};
    tuneProposal.changes.forEach((c) => { next[c.key] = c.to; });
    setParams((prev) => ({ ...prev, ...next }));
    showToast("Optimiser result applied", "success");
    setTuneProposal(null);
    setIsTuneModalOpen(false);
    setTimeout(() => document.getElementById("btn-run")?.click(), 800);
  };

  // POST AUTO_TUNE_ENDPOINT: the deterministic optimiser over this quarter-car model.
  // It minimises ISO 2631-1 Wk-weighted RMS body acceleration with a suspension-travel
  // penalty, under a damping-ratio floor and a static-sag band that the server derives and
  // states. Four statuses come back and they are not interchangeable: converged,
  // constraint_limited (a valid answer that a bound decided), budget_exhausted (a partial
  // point that says so) and failed (an error, with no point at all).
  const runAutoTune = async () => {
    if (isTuning) return;
    setIsTuning(true);
    setTuneProposal(null);
    setTuneReport(null);
    try {
      const res = await fetchWithAuth(AUTO_TUNE_ENDPOINT, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify({ ...buildPayload(), max_travel: 0.08 }),
      });
      const data = await res.json().catch(() => null);
      const status = data?.status === "success" ? "converged" : data?.status;
      const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
      const ks = num(data?.optimal_ks) ?? num(data?.best_evaluated_ks);
      // The damper the statement describes, on every status. optimal_c and best_evaluated_c
      // only exist on some paths, so they are the fallback rather than the first choice.
      const c  = num(data?.damper_reported_ns_per_m) ?? num(data?.optimal_c)  ?? num(data?.best_evaluated_c);
      const determined = Array.isArray(data?.constraint_limited_by) ? data.constraint_limited_by : [];
      const note = typeof data?.constraint_limited_note === "string"
        ? data.constraint_limited_note
        : typeof data?.failure_reason?.text === "string" ? data.failure_reason.text : null;

      const badge =
        status === "constraint_limited"
          ? `Constraint-limited: ${determined.includes("spring_rate") ? "spring rate" : ""}${
              determined.includes("spring_rate") && determined.includes("damping_ratio") ? " and " : ""
            }${determined.includes("damping_ratio") ? "damping ratio" : ""} set by a bound, not by the objective`
          : status === "budget_exhausted"
            ? "Best evaluated point - the search did not converge"
            : status === "converged"
              ? "Converged: an interior optimum for this model"
              : "Failed: no point was evaluated";

      setTuneReport({
        status: status === "converged" || status === "constraint_limited" || status === "budget_exhausted" ? status : "failed",
        badge,
        ks,
        c,
        rms: num(data?.metrics?.rms_body_accel_wk) ?? num(data?.rms_body_accel_wk),
        sagMm: num(data?.metrics?.static_sag_mm) ?? num(data?.sag_mm),
        zeta: num(data?.metrics?.damping_ratio_zeta) ?? num(data?.zeta),
        note,
        dampingFloor: typeof data?.assumptions?.damping_floor?.statement === "string"
          ? data.assumptions.damping_floor.statement : null,
        sagBand: typeof data?.assumptions?.sag_band?.statement === "string"
          ? data.assumptions.sag_band.statement : null,
        damperStatement: typeof data?.identification?.damping_ratio?.statement === "string"
          ? data.identification.damping_ratio.statement : null,
      });

      if (!res.ok || !status || status === "failed") {
        // Failed keeps the toast, and there is no point to show: nothing was evaluated.
        showToast(formatApiError(data, "The optimiser failed"), "error");
        return;
      }

      const changes: { key: string; from: number; to: number }[] = [];
      if (ks !== null && Math.abs(ks - params.k_s) > 1) {
        changes.push({ key: "k_s", from: params.k_s, to: Math.round(ks) });
      }
      if (c !== null && Math.abs(c - params.c) > 1) {
        changes.push({ key: "c", from: params.c, to: Math.round(c) });
      }
      if (changes.length === 0) {
        showToast("The optimiser found no spring or damper change worth making from here", "info");
        return;
      }
      setTuneProposal({
        changes,
        label:
          status === "constraint_limited"
            ? "Constraint-limited point, not an optimum"
            : status === "budget_exhausted"
              ? "Best evaluated point, not an optimum"
              : "Optimum for this model",
        detail: note ?? (typeof data?.message === "string" ? data.message : ""),
      });
      if (status === "budget_exhausted") {
        // The failure stays visible: the toast reports it, the panel keeps the point.
        showToast("The search did not converge; showing the best point it evaluated", "error");
      }
    } catch (err) {
      showToast(formatApiError(err, "Failed to reach the optimiser"), "error");
    } finally {
      setIsTuning(false);
    }
  };

  // ————————————————— Derived: PSD from acceleration time series (Welch-style via FFT) —————
  const psdData = useMemo(() => {
    if (!results || results.error) return null;
    if (!results.psd_freqs || !results.psd_values) return null;
    if (!Array.isArray(results.psd_freqs) || !Array.isArray(results.psd_values)) return null;
    return {
      freqs: results.psd_freqs as number[],
      psd: results.psd_values as number[]
    };
  }, [results]);

  // MED-07: Forces computed from SNAPSHOTTED params (simParams), not current live params
  const forces = useMemo(() => {
    if (!results || results.error) return null;
    const p = simParams ?? params; // fall back to current if snapshot not yet available
    const zs = results.z_s as number[];
    const zu = results.z_u as number[];
    const vs = results.dz_s as number[];
    const vu = results.dz_u as number[];
    if (!Array.isArray(zs) || !Array.isArray(zu) || !Array.isArray(vs) || !Array.isArray(vu)) return null;
    const ksVal = typeof p?.k_s === "number" ? p.k_s : 35000;
    const mrVal = typeof p?.MR === "number" ? p.MR : 1.0;
    const cVal  = typeof p?.c === "number" ? p.c : 1500;
    const kw = ksVal * mrVal * mrVal;
    const cw = cVal   * mrVal * mrVal;
    const F_spring = zs.map((z, i) => kw * (z - (zu[i] ?? 0)));
    const F_damper = vs.map((v, i) => cw * (v - (vu[i] ?? 0)));
    const F_total  = F_spring.map((fs, i) => fs + (F_damper[i] ?? 0));
    const relVel   = vs.map((v, i) => v - (vu[i] ?? 0));
    return { F_spring, F_damper, F_total, relVel };
  }, [results, simParams, params]); // NOT dependent on live `params`

  // Zero-lie gate: a verdict requires real, non-empty, physically valid simulation data -
  // never render stale results for invalid parameters (e.g. k_s <= 0 or c <= 0).
  const paramValidationError = validateParams();
  const effectiveError = paramValidationError || simError;
  const hasResults = Boolean(
    !paramValidationError && results && !results.error && Array.isArray(results.time) && results.time.length > 0
  );

  const r = results as Record<string, unknown> & {
    time: number[]; z_s: number[]; z_u: number[]; z_r: number[];
    dz_s: number[]; dz_u: number[];
    ddz_s: number[]; susp_travel: number[]; tire_defl: number[];
    tire_load_var: number[];
    freq_hz: number[]; transmissibility_body: number[];
    transmissibility_wheel: number[]; bode_magnitude_db: number[];
    bode_phase_deg: number[];
    f_n_s: number; f_n_u: number; zeta_s: number | null; zeta_u: number | null;
    omega_n_s: number; c_crit_s: number;
    peak_transmissibility: number; freq_at_peak_tx: number;
    rms_body_accel: number; rms_body_accel_wk: number;
    rms_susp_travel: number; rms_tire_load: number;
    peak_susp_travel: number; comfort_rating: string; k_w: number;
  } | null;

  // V2 verdict, ledger and pinned PDF rows.
  const verdict = verdictStatus({ isRunning, error: effectiveError, hasResults, validityTier: validity ? resolveValidityTier(validity) : null, hasBaseline: false });
  const ledgerSource = (results as any)?.run_id ? `solver run ${(results as any).run_id}` : "this session's solver run";
  const ledgerRows = useMemo(
    () => (hasResults ? quarterCarLedgerRows(r as any, (simParams ?? params) as any, verdict.status, ledgerSource) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [hasResults, r, simParams, params, verdict.status, ledgerSource],
  );
  const [pinnedPdfRows, setPinnedPdfRows] = useState<PinnedLedgerRow[]>([]);
  const handlePinned = useCallback((rows: LedgerRow[]) => setPinnedPdfRows(toPinnedPdfRows(rows)), []);

  return (
    <div className="h-full flex flex-col p-5 pt-3 gap-3 min-h-0">

      {/* Toast */}
      {toast && (
        <div role="alert" aria-live="polite" className={`fixed top-14 right-4 z-50 flex items-center gap-3 px-4 py-3 rounded-xl
          shadow-2xl border text-sm font-medium transition-all
          ${toast.type === "success"
            ? "bg-[#0a1f12] border-signal/40 text-signal"
            : "bg-[#1f0a0a] border-red-800/50 text-red-300"}`}
        >
          {toast.msg}
          <button
            onClick={() => setToast(null)}
            aria-label="Dismiss notification"
            className="opacity-50 hover:opacity-100 ml-1 p-0.5"
          >
            <X size={13} />
          </button>
        </div>
      )}

      {/* Screen Reader Live Solver Announcer */}
      <div className="sr-only" role="status" aria-live="polite">
        {isRunning
          ? "Solving 2-DOF quarter car ODE system..."
          : results && !("error" in results && results.error)
          ? formatSimulationToast(results as { f_n_s?: number; zeta_s?: number } | null)
          : ""}
      </div>


      {/* Setup Auto-Tune Modal */}
      {isTuneModalOpen ? (
        <div
          className="fixed inset-0 z-[200] flex items-center justify-center bg-black/60 backdrop-blur-sm p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="autotune-modal-title"
          onKeyDown={(e) => {
            if (e.key === "Escape") setIsTuneModalOpen(false);
          }}
        >
          <div className="w-full max-w-lg bg-panel border border-hairline rounded-2xl p-6 shadow-2xl">
            <h3 id="autotune-modal-title" className="text-lg font-semibold text-white flex items-center gap-2 mb-2">
              <Sparkles className="text-signal" size={20} /> Setup Auto-Tuner
            </h3>
            <p className="text-sm text-gray-400 mb-2">
              A bounded search over this quarter-car model. It minimises ISO 2631-1 Wk-weighted RMS body acceleration with a suspension-travel penalty, on the road profile set on this page, under a damping-ratio floor and a static-sag band. The server states both, with where the sag band came from, in the result below.
            </p>
            <p className="text-sm text-gray-400 mb-4">
              It optimises the model, not the car: the result is the best spring rate and damper this solver finds for that input, not a measurement. Applying it re-runs the solver so you can compare.
            </p>
            {tuneReport ? (
              <div
                className="mb-4 rounded-xl border border-hairline bg-carbon p-3"
                data-testid="autotune-report-panel"
                data-status={tuneReport.status}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-gray-200">{tuneReport.badge}</span>
                </div>
                {tuneReport.ks !== null || tuneReport.c !== null ? (
                  <table className="w-full text-xs font-mono text-gray-300">
                    <tbody>
                      <tr>
                        <td className="py-0.5 pr-2 text-gray-400">k_s / c</td>
                        <td className="py-0.5 text-signal">
                          {tuneReport.ks !== null ? Math.round(tuneReport.ks) : "-"} N/m /{" "}
                          {tuneReport.c !== null ? Math.round(tuneReport.c) : "-"} Ns/m
                        </td>
                      </tr>
                      <tr>
                        <td className="py-0.5 pr-2 text-gray-400">RMS / sag / zeta</td>
                        <td className="py-0.5 text-gray-300">
                          {tuneReport.rms !== null ? tuneReport.rms.toFixed(3) : "-"} m/s² /{" "}
                          {tuneReport.sagMm !== null ? tuneReport.sagMm.toFixed(0) : "-"} mm /{" "}
                          {tuneReport.zeta !== null ? tuneReport.zeta.toFixed(2) : "-"}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                ) : null}
                {tuneReport.note ? (
                  <p className="mt-2 text-xs text-gray-400" data-testid="autotune-report-note">{tuneReport.note}</p>
                ) : null}
                {tuneReport.damperStatement ? (
                  <p className="mt-2 text-xs text-amber-400/90" data-testid="autotune-damper-note">
                    {tuneReport.damperStatement}
                  </p>
                ) : null}
                {tuneReport.dampingFloor || tuneReport.sagBand ? (
                  <ul className="mt-2 space-y-1 text-[11px] leading-relaxed text-gray-500">
                    {tuneReport.sagBand ? <li>{tuneReport.sagBand}</li> : null}
                    {tuneReport.dampingFloor ? <li>{tuneReport.dampingFloor}</li> : null}
                  </ul>
                ) : null}
              </div>
            ) : null}
            {tuneProposal ? (
              <div className="mb-4 rounded-xl border border-hairline bg-carbon p-3" data-testid="ai-proposal-panel">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-gray-200">{tuneProposal.label}</span>
                </div>
                <table className="w-full text-xs font-mono text-gray-300">
                  <tbody>
                    {tuneProposal.changes.map((c) => (
                      <tr key={c.key}>
                        <td className="py-0.5 pr-2 text-gray-400">{c.key}</td>
                        <td className="py-0.5 pr-2 line-through text-fault">{c.from}</td>
                        <td className="py-0.5 pr-2 text-gray-400">&rarr;</td>
                        <td className="py-0.5 text-signal">{c.to}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {tuneProposal.detail ? (
                  <p className="mt-2 text-xs font-mono text-gray-500">{tuneProposal.detail}</p>
                ) : null}
                <div className="flex justify-end gap-2 mt-3">
                  <button
                    type="button"
                    onClick={() => setTuneProposal(null)}
                    className="px-3 py-1.5 text-xs text-gray-300 hover:text-white transition-colors"
                  >
                    Discard
                  </button>
                  <button
                    type="button"
                    onClick={applyTuneProposal}
                    data-testid="ai-proposal-apply"
                    className="px-3 py-1.5 text-xs font-bold rounded-lg bg-signal text-black hover:opacity-90 transition-colors"
                  >
                    Apply &amp; re-run
                  </button>
                </div>
              </div>
            ) : null}
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => { setIsTuneModalOpen(false); setTuneProposal(null); }}
                className="px-4 py-2 text-sm text-gray-300 hover:text-white transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={runAutoTune}
                disabled={isTuning}
                className="px-5 py-2 bg-signal text-black hover:opacity-90 rounded-xl text-sm font-bold flex items-center gap-2 transition-colors disabled:opacity-50"
              >
                {isTuning ? "Optimising..." : "Run optimiser"} <Sparkles size={14} />
              </button>
            </div>
          </div>
        </div>
      ) : null}

      <StudioCockpit
        pageId="quarter-car"
        title="Quarter Car"
        subtitle="2-DOF vertical dynamics · impedance matrix FRF · ISO 2631-1 Wk weighting"
        methodLabel="2-DOF"
        status={{
          label: verdict.label ?? (hasResults ? "Run" : "Not run"),
          tone: verdict.status === "VERIFIED" ? "ok" : verdict.status === "FAILED" ? "bad" : verdict.status === "NOT_RUN" ? "idle" : "warn",
        }}
        numbers={[
          { id: "qcar.number.sprung_fn", provenance: "DERIVED", provenanceReason: QCAR_OUTPUT_ORIGIN_REASON, label: "Sprung ƒₙ (coupled)", value: hasResults ? Number((r as any)?.f_n_s ?? NaN).toFixed(2) : "\u2014", unit: "Hz" },
          { id: "qcar.number.sprung_zeta", provenance: "DERIVED", provenanceReason: QCAR_OUTPUT_ORIGIN_REASON, label: "Sprung ζ (coupled)", value: hasResults && typeof (r as any)?.zeta_s === "number" ? (r as any).zeta_s.toFixed(3) : "\u2014" },
          { id: "qcar.number.rms_body_accel_wk", provenance: "DERIVED", provenanceReason: QCAR_OUTPUT_ORIGIN_REASON, label: "RMS body accel (Wk)", value: hasResults ? Number((r as any)?.rms_body_accel_wk ?? (r as any)?.rms_body_accel ?? NaN).toFixed(3) : "\u2014", unit: "m/s2" },
          { id: "qcar.number.peak_susp_travel", provenance: "DERIVED", provenanceReason: QCAR_OUTPUT_ORIGIN_REASON, label: "Peak suspension travel", value: hasResults && typeof (r as any)?.peak_susp_travel === "number" ? ((r as any).peak_susp_travel * 1000).toFixed(1) : "\u2014", unit: "mm" },
        ]}
        primaryAction={{ label: "Run Solver", onClick: () => runSimulation(), loading: isRunning, disabled: Boolean(paramValidationError) }}
        secondaryActions={
          <>
            <SimHistory storageKey="sl_sim_history_qcar" onRestore={(p) => { setParams(prev => ({ ...prev, ...p })); showToast("Restored from history", "success"); }} />
            <button onClick={saveProfile} disabled={isSaving}
              className="rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-gray-200 hover:border-signal hover:text-signal disabled:opacity-40">
              {isSaving ? "Saving..." : "Save Setup"}
            </button>
            <PDFExport captureId="sim-report" fileName={`QCar_${Math.round(params.k_s)}_${Math.round(params.c)}`} pinnedRows={pinnedPdfRows}
              metrics={quarterCarExportMetrics(results)}
              disabled={isRunning}
              disabledReason="A solve is running. The export opens when it finishes." />
            <DataExport
              results={results}
              fileName={`QCar_${Math.round(params.k_s)}_${Math.round(params.c)}`}
              disabled={isRunning}
              disabledReason="A solve is running. The export opens when it finishes."
            />
            <button onClick={() => setAutoRun(!autoRun)}
              className={`rounded border px-2.5 py-1 font-mono text-xs ${autoRun ? "border-signal/40 bg-signal/10 text-signal" : "border-hairline bg-carbon text-gray-300 hover:border-signal"}`}>
              {autoRun ? "Live update on" : "Live update"}
            </button>
            <PlanGate required="PRO" compact feature="Auto-Tune">
              <button onClick={() => setIsTuneModalOpen(true)} disabled={isTuning}
                className="rounded border border-signal/40 bg-signal/10 px-2.5 py-1 font-mono text-xs text-signal disabled:opacity-40">
                Auto-Tune
              </button>
            </PlanGate>
          </>
        }
        leftCards={
          <>
            <VerdictRail
              status={verdict.status}
              statusLabel={verdict.label}
              heroes={[
                { label: "Sprung ƒₙ (coupled)", value: hasResults ? (r as any)?.f_n_s : null, unit: "Hz", decimals: 2 },
                { label: "Sprung ζ (coupled)", value: hasResults && typeof (r as any)?.zeta_s === "number" ? (r as any).zeta_s : null, decimals: 3 },
                { label: "RMS body accel (Wk)", value: hasResults ? ((r as any)?.rms_body_accel_wk ?? (r as any)?.rms_body_accel) : null, unit: "m/s2", decimals: 3 },
                { label: "Peak suspension travel", value: hasResults && typeof (r as any)?.peak_susp_travel === "number" ? (r as any).peak_susp_travel * 1000 : null, unit: "mm", decimals: 1 },
              ]}
              solverVersion={(hasResults ? (results as any)?.solver_version : null)}
              runId={(hasResults ? (results as any)?.run_id : null)}
              inputSha256={(hasResults ? (results as any)?.input_sha256 : null)}
            />
            <StudioCard title="Test conditions" testId="qcar-test-conditions">
              <dl className="space-y-1 text-xs">
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Road profile</dt>
                  <dd className="truncate font-mono text-gray-100">{params.road_profile}</dd>
                </div>
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Amplitude</dt>
                  <dd className="font-mono text-gray-100">{params.amplitude} m</dd>
                </div>
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Duration</dt>
                  <dd className="font-mono text-gray-100">{params.duration} s</dd>
                </div>
              </dl>
            </StudioCard>
          </>
        }
        numbersColumn={{
          rows: [
            { label: "Sprung mass", value: Number(params.m_s).toFixed(0), unit: "kg" },
            { label: "Unsprung mass", value: Number(params.m_u).toFixed(0), unit: "kg" },
            { label: QUARTER_CAR_SPRING_RATE_LABEL, value: Number(params.k_s).toFixed(0), unit: "N/m" },
            { label: "Damping (at damper)", value: Number(params.c).toFixed(0), unit: "Ns/m" },
            { label: "Wheel damping", value: wheelDampingNPerM(Number(params.c), Number(params.MR)).toFixed(1), unit: "Ns/m" },
            { label: "Tire stiffness", value: Number(params.k_t).toFixed(0), unit: "N/m" },
            { label: "Motion ratio", value: Number(params.MR).toFixed(2) },
            { label: "Wheel rate", value: (Number(params.k_s) * Number(params.MR) ** 2).toFixed(0), unit: "N/m" },
            { label: "Road profile", value: String(params.road_profile) },
            { label: "Amplitude", value: String(params.amplitude), unit: "m" },
            { label: "Frequency", value: String(params.frequency ?? "\u2014"), unit: "Hz" },
            { label: "Duration", value: String(params.duration), unit: "s" },
          ],
          allInputs: (
            <div className="space-y-4">
        <div className="w-full lg:w-60 lg:shrink-0 bg-[#111113] border border-[#1e1e1e] rounded-xl overflow-y-auto custom-scrollbar">
          <div className="px-4 py-3 border-b border-[#1e1e1e] sticky top-0 bg-[#0d0d0f] z-10">
            <h2 className="text-xs font-semibold text-gray-300 flex items-center gap-2">
              <Settings2 size={13} className="text-signal" /> Parameters
            </h2>
          </div>
          <div className="p-4 space-y-5">
            <VehiclePresets onSelect={(p) => {
              setParams(prev => ({ ...prev, ...p.params, road_profile: p.road_profile.profile_type, amplitude: p.road_profile.amplitude, frequency: p.road_profile.frequency, duration: p.road_profile.duration }));
              // A preset is a named example car, not the user's car: say which one.
              for (const key of Object.keys(p.params) as QCarNumberKey[]) {
                fieldOrigin.markAssumed(key, `loaded from the "${p.name}" preset, an example vehicle rather than your car`);
              }
            }} />
            <ParamSection title="Mass">
              <ParameterInput label="Sprung Mass"   val={params.m_s} unit="kg"    min={1}    hasError={params.m_s <= 0} {...paramProps("m_s")} />
              <ParameterInput label="Unsprung Mass" val={params.m_u} unit="kg"    min={1}    hasError={params.m_u <= 0} {...paramProps("m_u")} />
            </ParamSection>
            <ParamSection title="Suspension">
              <ParameterInput label={QUARTER_CAR_SPRING_RATE_LABEL} val={params.k_s} unit="N/m"   step={500} hasError={params.k_s <= 0} {...paramProps("k_s")} />
              <ParameterInput label="Damper rate" val={params.c} unit="N·s/m" step={50} hasError={params.c <= 0} hint={dampingBasisHint(params.c, params.MR)} hintTitle={dampingBasisTitle(params.c, params.MR)} hintBelow {...paramProps("c")} />
              <ParameterInput label="Tire Stiffness" val={params.k_t} unit="N/m"   step={5000} hasError={params.k_t <= 0} {...paramProps("k_t")} />
              <ParameterInput label="Motion Ratio (spring/wheel)"   val={params.MR}  unit="—"     step={0.01} min={0.1} hasError={params.MR <= 0} {...paramProps("MR")} />
              {paramValidationError && (
                <div role="alert" data-testid="qcar-param-error" className="p-2.5 rounded-lg bg-red-950/40 border border-red-500/40 text-xs text-red-300 font-mono leading-snug">
                  {paramValidationError}
                </div>
              )}
              <DamperLUTInput 
                label="Non-Linear Damper Curve"
                isActive={params.damper_curve_v !== null}
                onApply={(v, f) => setParams({ ...params, damper_curve_v: v, damper_curve_f: f })}
                onClear={() => setParams({ ...params, damper_curve_v: null, damper_curve_f: null })}
              />
            </ParamSection>
            <ParamSection title="Road Profile">
              <div className="flex justify-between items-center gap-2">
                <label htmlFor="qcar-road-profile" className="text-xs text-gray-400 flex-1">Profile</label>
                <select id="qcar-road-profile" aria-label="Road Profile Type" value={params.road_profile} onChange={(e) => setParams({ ...params, road_profile: e.target.value })}
                  className="bg-[#0d0d0d] border border-[#252525] text-xs rounded-lg px-2 py-1.5 text-white w-[7.5rem]
                    focus:outline-none focus:border-signal/60 focus:ring-1 focus:ring-signal/15">
                  {ROAD_PROFILES.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
                </select>
              </div>
              <ParameterInput label="Amplitude" val={params.amplitude} unit="m"  step={0.005} min={0.001} onChange={(v) => setParams({ ...params, amplitude: v })} />
              <ParameterInput label="Duration"  val={params.duration}  unit="s"  step={0.5}   min={0.5}   onChange={(v) => setParams({ ...params, duration:  v })} />
              {params.road_profile === "sine" && (
                <ParameterInput label="Frequency" val={params.frequency} unit="Hz" step={0.5} min={0.1} onChange={(v) => setParams({ ...params, frequency: v })} />
              )}
              {/* ARCH-05: ISO 8608 road class and speed controls */}
              {params.road_profile === "iso8608" && (
                <>
                  <div className="flex justify-between items-center gap-2">
                    <label htmlFor="qcar-iso-class" className="text-xs text-gray-400 flex-1">Road Class</label>
                    <select
                      id="qcar-iso-class"
                      aria-label="ISO 8608 Road Class"
                      value={params.iso_class}
                      onChange={(e) => setParams({ ...params, iso_class: e.target.value as IsoClass })}
                      className="bg-[#0d0d0d] border border-[#252525] text-xs rounded-lg px-2 py-1.5 text-white w-[7.5rem] focus:outline-none focus:border-signal/60">
                      {ISO_CLASSES.map((cls) => (
                        <option key={cls} value={cls}>Class {cls}</option>
                      ))}
                    </select>
                  </div>
                  <ParameterInput label="Speed" val={params.speed_mps} unit="m/s" step={5} min={1} onChange={(v) => setParams({ ...params, speed_mps: v })} />
                </>
              )}
              <div className="pt-2 border-t border-[#1e1e1e]">
                <span className="text-xs text-gray-400 block mb-1.5">Custom Road CSV</span>
                <RoadProfileUpload
                  loaded={customRoad}
                  onLoad={(prof) => {
                    setCustomRoad(prof);
                    const maxAmp = prof.displacement.reduce((acc, v) => Math.max(acc, Math.abs(v)), 0);
                    setParams((prev) => ({
                      ...prev,
                      road_profile: "random",
                      amplitude: Math.max(0.001, Number((maxAmp > 0 ? maxAmp : prev.amplitude).toFixed(4))),
                      duration: Math.min(60, Math.max(0.5, Number(prof.duration.toFixed(2)))),
                    }));
                    showToast(`Loaded road CSV: ${prof.fileName} (${prof.pointCount} pts)`, "success");
                  }}
                  onClear={() => setCustomRoad(null)}
                />
              </div>
            </ParamSection>

            {/* Derived params display */}
            <ParamSection title="Derived">
              {(() => {
                // Derived from what the fields show, so the numbers here never trail
                // the input being edited. Display only: the solver gets `params`.
                const d = shownParams;
                const validGeom = d.k_s > 0 && d.MR > 0 && d.m_s > 0 && d.m_u > 0 && d.k_t > 0;
                const kw = validGeom ? d.k_s * d.MR * d.MR : 0;
                const cw = d.c > 0 && d.MR > 0 ? d.c * d.MR * d.MR : 0;
                const fs = kw > 0 ? (1 / (2 * Math.PI)) * Math.sqrt(kw / d.m_s) : null;
                const fu = validGeom ? (1 / (2 * Math.PI)) * Math.sqrt((kw + d.k_t) / d.m_u) : null;
                const zeta = kw > 0 && cw > 0 ? cw / (2 * Math.sqrt(kw * d.m_s)) : null;
                const staticDeflMm = kw > 0 ? (d.m_s * 9.81) / kw * 1000 : null;
                return (
                  <div className="space-y-1.5 font-mono text-xs">
                    <div className="flex justify-between text-zinc-400">
                      <span>Sprung Freq f_s</span>
                      <span className="text-signal font-bold">{fs !== null && Number.isFinite(fs) ? `${fs.toFixed(2)} Hz` : "Not available"}</span>
                    </div>
                    <div className="flex justify-between text-zinc-400">
                      <span>Unsprung Freq f_u</span>
                      <span className="text-signal font-bold">{fu !== null && Number.isFinite(fu) ? `${fu.toFixed(2)} Hz` : "Not available"}</span>
                    </div>
                    <div className="flex justify-between text-zinc-400">
                      <span>Damping Ratio ζ</span>
                      <span className="text-signal font-bold">{zeta !== null && Number.isFinite(zeta) ? zeta.toFixed(3) : "Not available"}</span>
                    </div>
                    <div className="flex justify-between text-zinc-300">
                      <span>Wheel Rate k_w</span>
                      <span className="text-gray-400">{kw > 0 && Number.isFinite(kw) ? `${kw.toFixed(0)} N/m` : "Not available"}</span>
                    </div>
                    <div className="flex justify-between text-zinc-300">
                      <span>Mass Ratio μ</span>
                      <span className="text-gray-400">{d.m_s > 0 ? (d.m_u / d.m_s).toFixed(3) : "Not available"}</span>
                    </div>
                    <div className="flex justify-between text-zinc-300">
                      <span>Static Defl.</span>
                      <span className="text-gray-400">{staticDeflMm !== null && Number.isFinite(staticDeflMm) ? `${staticDeflMm.toFixed(1)} mm` : "Not available"}</span>
                    </div>
                    <div className="pt-1 border-t border-[#1e1e1e] text-xs text-zinc-300 leading-tight">
                      k_w = k_s × MR²&nbsp;&nbsp;|&nbsp;&nbsp;MR = spring travel / wheel travel
                    </div>
                  </div>
                );
              })()}
            </ParamSection>
          </div>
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
        onUndo={undoParams}
        onRedo={redoParams}
        onReset={() => setParams(DEFAULT_QCAR_PARAMS)}
        onSave={saveProfile}
        inventory={QCAR_INVENTORY}
      >
        <div id="sim-report" className="flex flex-1 flex-col gap-3 min-w-0">

          {/* Instant Analytical Modal Strip */}
          {(() => {
            const validGeom = params.k_s > 0 && params.MR > 0 && params.m_s > 0 && params.m_u > 0 && params.k_t > 0;
            const kw = validGeom ? params.k_s * params.MR * params.MR : 0;
            const cw = params.c > 0 && params.MR > 0 ? params.c * params.MR * params.MR : 0;
            const fs = kw > 0 ? (1 / (2 * Math.PI)) * Math.sqrt(kw / params.m_s) : null;
            const fu = validGeom ? (1 / (2 * Math.PI)) * Math.sqrt((kw + params.k_t) / params.m_u) : null;
            const zeta = kw > 0 && cw > 0 ? cw / (2 * Math.sqrt(kw * params.m_s)) : null;
            return (
              <div className="bg-[#111113] border border-[#1e1e1e] rounded-xl px-4 py-2 flex flex-wrap items-center justify-between gap-3 shrink-0 font-mono text-xs">
                <span className="text-xs uppercase tracking-wider text-zinc-300 font-semibold">
                  Analytical Preview (Uncoupled 1-DOF: k_w / m_s)
                </span>
                <div className="flex flex-wrap items-center gap-5">
                  <div>
                    <span className="text-zinc-400 mr-1.5">Sprung f_s (uncoupled):</span>
                    <span className="text-signal font-bold">{fs !== null && Number.isFinite(fs) ? `${fs.toFixed(2)} Hz` : "Not available"}</span>
                  </div>
                  <div>
                    <span className="text-zinc-400 mr-1.5">Unsprung f_u (uncoupled):</span>
                    <span className="text-signal font-bold">{fu !== null && Number.isFinite(fu) ? `${fu.toFixed(2)} Hz` : "Not available"}</span>
                  </div>
                  <div>
                    <span className="text-zinc-400 mr-1.5">Damping ζ (uncoupled):</span>
                    <span className="text-signal font-bold">{zeta !== null && Number.isFinite(zeta) ? zeta.toFixed(3) : "Not available"}</span>
                  </div>
                  <div>
                    <span className="text-zinc-400 mr-1.5">Wheel Rate k_w:</span>
                    <span className="text-zinc-100">{kw > 0 && Number.isFinite(kw) ? `${kw.toFixed(0)} N/m` : "Not available"}</span>
                  </div>
                </div>
              </div>
            );
          })()}

          {/* Empty state (only when no results and no active validation/sim error) */}
          {!hasResults && !isRunning && !effectiveError && (
            <div className="flex-1 bg-[#111113] border border-[#1e1e1e] rounded-xl p-6 flex flex-col items-center justify-center gap-4">
              <div className="w-16 h-16 rounded-2xl bg-signal/5 border border-signal/15 flex items-center justify-center">
                <Activity size={32} strokeWidth={1} className="text-signal/50" />
              </div>
              <div className="text-center max-w-full">
                <p className="text-sm font-semibold text-gray-400 mb-1">
                  Configure parameters and click <span className="text-signal">Run Solver</span>
                </p>
                <p className="text-xs text-zinc-300 leading-relaxed">
                  2-DOF quarter car · <SolverBadge /> · Impedance matrix FRF · ISO 2631-1 Wk weighting
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2 sm:gap-4 mt-4">
                  {["Transmissibility", "Bode Magnitude + Phase", "PSD", "Phase Portrait", "F-V Diagram"].map((t) => (
                    <span key={t} className="text-xs text-zinc-300 bg-[#141416] border border-[#252525] px-2 py-1 rounded-lg">{t}</span>
                  ))}
                </div>
              </div>
            </div>
          )}



          {/* Loading */}
          {isRunning && !hasResults && (
            <div className="flex flex-col gap-3 flex-1 overflow-hidden">
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 shrink-0">
                {[1, 2, 3, 4, 5].map((i) => (
                  <div key={i} className="h-16 bg-[#141416] border border-[#1e1e1e] rounded-xl animate-pulse" />
                ))}
              </div>
              <div className="flex-1 min-h-0 bg-[#111113] border border-[#1e1e1e] rounded-xl flex items-center justify-center relative overflow-hidden">
                <div className="absolute inset-0 bg-gradient-to-b from-[#111113] to-[#0a0a0c] animate-pulse" />
                <div className="flex flex-col items-center gap-3 z-10">
                  <Loader2 size={36} className="text-signal animate-spin" />
                  <p className="text-xs text-signal font-sans leading-relaxed tracking-widest font-bold">
                    {loadingStage === "VALIDATING" && "VALIDATING PARAMETERS & BOUNDS"}
                    {loadingStage === "DISPATCHING" && "DISPATCHING TO PHYSICS CORE"}
                    {loadingStage === "SOLVING_ODE" && "SOLVING ADAPTIVE RK45 ODE SYSTEM"}
                    {loadingStage === "COMPUTING_PSD" && "COMPUTING ISO 8608 PSD & FREQUENCY RESPONSE"}
                    {loadingStage === "EVALUATING_KPIS" && "EVALUATING ISO 2631-1 KPIS"}
                    {!loadingStage && "SOLVING IMPLICIT ODE"}
                  </p>
                  <p className="text-xs text-gray-400 font-sans leading-relaxed">Real-time state integration in progress</p>
                  <button
                    type="button"
                    onClick={cancelSimulation}
                    className="mt-2 px-3 py-1 bg-red-950/60 border border-red-500/40 hover:bg-red-900/80 text-red-200 rounded-lg text-xs font-mono transition-all flex items-center gap-1.5"
                  >
                    <X size={13} /> Cancel Simulation
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Error: show centered full error if no valid results exist (including invalid k_s <= 0 or c <= 0) */}
          {!hasResults && !isRunning && Boolean(results?.error || effectiveError) && (
            <div className="flex-1 bg-[#111113] border border-red-900/30 rounded-xl p-6 flex flex-col items-center justify-center">
              <EngineeringErrorDisplay
                error={(results as any)?.message || effectiveError}
                onRetry={paramValidationError ? undefined : retrySimulation}
                onDismiss={() => setSimError(null)}
                retryCount={retryCount}
              />
            </div>
          )}

          {/* Results */}
          {hasResults && r && (
            <div id="sim-report" className="flex flex-col gap-3 flex-1 overflow-y-auto min-h-0 custom-scrollbar pr-1">

              {/* Floating Non-Destructive Error HUD */}
              {simError && (
                <EngineeringErrorDisplay
                  error={simError}
                  onRetry={retrySimulation}
                  onDismiss={() => setSimError(null)}
                  retryCount={retryCount}
                />
              )}

              {/* Issue 16: MODEL VALIDITY — how much to trust this result */}
              <ModelValidity report={validity} />

              {/* 5 Primary User Questions: Engineering Decision Engine */}
              <EngineeringDecisionCard
                currentParams={params}
                baselineParams={simParams}
                results={r}
                validity={validity}
              />

              {/* Trace manager */}
              <TraceManager currentResult={r as any} currentParams={params} traces={traces} setTraces={setTraces} deltaMode={deltaMode} setDeltaMode={setDeltaMode} />

              {/* KPI Ribbon — 8 cards */}
              <KPIRibbon r={r} MR={params.MR} />
              <SetupScoreBadge
                rmsBodyAccel={r.rms_body_accel}
                rmsTireLoadN={r.rms_tire_load}
                peakSuspTravelM={r.peak_susp_travel}
                staticLoadN={(params.m_s + params.m_u) * 9.81}
                runKey={`${r.time.length}-${r.rms_body_accel}-${r.rms_tire_load}`}
              />

              {/* Tab nav */}
              <PlotTabs tabs={TABS} activeTab={activeTab} onChange={setActiveTab} />

              {/* Plot area */}
              <div className="flex-1 bg-[#111113] border border-[#1e1e1e] rounded-xl overflow-hidden min-h-[480px]">

                {/* ── TAB 0: TIME DOMAIN — 2×2 grid ── */}

                {(
                  <section
                    id="panel-qcar.panel.time_domain"
                    data-testid="qcar-panel-time_domain"
                    data-panel-state={visibility.shown.includes("qcar.panel.time_domain") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.time_domain")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[350px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                    {/* Displacement */}
                    <PlotBox
                      title="Displacement"
                      description="Chassis sprung mass and wheel unsprung mass displacement time histories"
                      summaryData={[
                        { label: "Max Body Disp.", value: `${(maxOf(r.z_s) * 1000).toFixed(1)} mm` },
                        { label: "Min Body Disp.", value: `${(minOf(r.z_s) * 1000).toFixed(1)} mm` },
                        { label: "Max Wheel Disp.", value: `${(maxOf(r.z_u) * 1000).toFixed(1)} mm` },
                      ]}
                    >
                      <Plot
                        data={bDisp(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Displacement", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Displacement (mm)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [...cursorShape],
                        })}
                        onHover={onTimePlotHover}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Velocity */}
                    <PlotBox
                      title="Velocity"
                      description="Chassis sprung mass and wheel unsprung mass velocity time histories"
                      summaryData={[
                        { label: "Peak Body Vel.", value: `${(maxOf(r.dz_s) * 1000).toFixed(1)} mm/s` },
                        { label: "Min Body Vel.", value: `${(minOf(r.dz_s) * 1000).toFixed(1)} mm/s` },
                        { label: "Peak Wheel Vel.", value: `${(maxOf(r.dz_u) * 1000).toFixed(1)} mm/s` },
                      ]}
                    >
                      <Plot
                        data={bVel(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Velocity", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Velocity (mm/s)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [...cursorShape],
                        })}
                        onHover={onTimePlotHover}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Acceleration */}
                    <PlotBox
                      title="Sprung Acceleration"
                      description="Chassis sprung mass vertical acceleration compared to ISO 2631-1 comfortable threshold"
                      summaryData={[
                        { label: "Peak Acceleration", value: `${maxOf(r.ddz_s).toFixed(2)} m/s²` },
                        { label: "Min Acceleration", value: `${minOf(r.ddz_s).toFixed(2)} m/s²` },
                        { label: "ISO RMS", value: `${r.rms_body_accel.toFixed(3)} m/s²` },
                      ]}
                    >
                      <Plot
                        data={bAccel(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Sprung Acceleration", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Acceleration (m/s²)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0:  0.315, y1:  0.315, line: { color: "rgba(156,163,175,0.3)", dash: "dot", width: 1 } },
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: -0.315, y1: -0.315, line: { color: "rgba(156,163,175,0.3)", dash: "dot", width: 1 } },
                            ...cursorShape,
                          ],
                          annotations: [{ x: 0.02, xref: "paper", y: 0.315, yref: "y",
                            text: "ISO 0.315 m/s²", showarrow: false, font: { color: "#9CA3AF80", size: 9 }, xanchor: "left" }],
                        })}
                        onHover={onTimePlotHover}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Suspension Travel + Tire Deflection */}
                    <PlotBox
                      title="Suspension & Tire Deflection"
                      description="Relative suspension travel and tire deflection with assumed bump and droop stops (not taken from your car)"
                      summaryData={[
                        { label: "Max Susp Travel", value: `${(maxOf(r.susp_travel) * 1000).toFixed(1)} mm` },
                        { label: "Max Tire Deflection", value: `${(maxOf(r.tire_defl) * 1000).toFixed(1)} mm` },
                        { label: "Jounce stop (assumed)", value: "+60 mm, not from your car" },
                      ]}
                    >
                      <Plot
                        data={bTravel(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Suspension & Tire Deflection", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Deflection (mm)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0:  60, y1:  60, line: { color: "rgba(156,163,175,0.4)", dash: "dash", width: 1 } },
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: -40, y1: -40, line: { color: "rgba(156,163,175,0.4)", dash: "dash", width: 1 } },
                            ...cursorShape,
                          ],
                          annotations: [
                            { x: 0.02, xref: "paper", y: 60, yref: "y", text: "Assumed jounce stop (+60 mm)", showarrow: false, font: { color: "#9CA3AF", size: 8.5 }, xanchor: "left" },
                            { x: 0.02, xref: "paper", y: -40, yref: "y", text: "Assumed rebound stop (-40 mm)", showarrow: false, font: { color: "#9CA3AF", size: 8.5 }, xanchor: "left" },
                          ],
                        })}
                        onHover={onTimePlotHover}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* ── TAB 1: BODE / FRF — 2×2 ── */}

                {(
                  <section
                    id="panel-qcar.panel.bode_frf"
                    data-testid="qcar-panel-bode_frf"
                    data-panel-state={visibility.shown.includes("qcar.panel.bode_frf") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.bode_frf")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-1 lg:grid-cols-2 auto-rows-[350px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                    {/* Transmissibility linear */}
                    <PlotBox>
                      <Plot
                        data={bTrans(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Transmissibility |H(jω)|", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Frequency (Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log" },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Transmissibility (–)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [{ type: "line", x0: r.freq_at_peak_tx, x1: r.freq_at_peak_tx, y0: 0, y1: 1, yref: "paper",
                            line: { color: "rgba(156,163,175,0.2)", dash: "dot", width: 1 } }],
                          annotations: [{ x: Math.log10(r.freq_at_peak_tx), xref: "x", y: 0.98, yref: "paper",
                            text: `${r.freq_at_peak_tx.toFixed(2)} Hz`, showarrow: false, font: { color: "#888", size: 9 }, xanchor: "left", xshift: 4 }],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Bode Magnitude dB */}
                    <PlotBox>
                      <Plot
                        data={bBodeMag(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Bode — Magnitude", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Frequency (Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log" },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Magnitude (dB)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: 0, y1: 0, line: { color: "#333", dash: "dot", width: 1 } },
                          ],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Bode Phase */}
                    <PlotBox>
                      <Plot
                        data={bBodePhase(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Bode — Phase", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Frequency (Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log" },
                          // MIN-03: Auto-range phase axis based on actual data — clamp to [-200, 10] only as sensible default
                          ...(r.bode_phase_deg && r.bode_phase_deg.length > 0
                            ? { yaxis: { ...DARK_BASE.yaxis,
                                title: { text: "Phase (°)", font: { color: "#94A3B8", size: 10 } },
                                range: [
                                  Math.min(-10, Math.floor(minOf(r.bode_phase_deg) / 10) * 10 - 10),
                                  Math.max(10, Math.ceil(maxOf(r.bode_phase_deg) / 10) * 10 + 10),
                                ] } }
                            : {}),
                          shapes: [
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: -90, y1: -90, line: { color: "#333", dash: "dot", width: 1 } },
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: -180, y1: -180, line: { color: "#333", dash: "dot", width: 1 } },
                          ],
                          annotations: [
                            { x: 0.02, xref: "paper", y: -90, yref: "y", text: "−90°", showarrow: false, font: { color: "#94A3B8", size: 9 }, xanchor: "left" },
                            { x: 0.02, xref: "paper", y: -180, yref: "y", text: "−180°", showarrow: false, font: { color: "#94A3B8", size: 9 }, xanchor: "left" },
                          ],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Dynamic Index — tire load variation */}
                    <PlotBox>
                      <Plot
                        data={bDynLoad(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Dynamic Tire Load Variation", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "ΔF_z (N)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: 0, y1: 0, line: { color: "#2a2a2a", width: 1 } },
                          ],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* — TAB 2: FORCES & ENERGY — 2×2 — */}

                {forces && (
                  <section
                    id="panel-qcar.panel.forces_energy"
                    data-testid="qcar-panel-forces_energy"
                    data-panel-state={visibility.shown.includes("qcar.panel.forces_energy") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.forces_energy")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-2 grid-rows-2 h-full gap-px bg-[#181818]">
                    {/* Spring + Damper force */}
                    <PlotBox>
                      <Plot
                        data={bForces(r, params, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Suspension Forces", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Force (N)", font: { color: "#94A3B8", size: 10 } } },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Damper F–V diagram */}
                    <PlotBox>
                      <Plot
                        data={bFV(r, params, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Damper Force–Velocity Diagram", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Relative Velocity (mm/s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Damper Force (N)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "line", x0: 0, x1: 0, y0: 0, y1: 1, yref: "paper", line: { color: "#2a2a2a", width: 1 } },
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: 0, y1: 0, line: { color: "#2a2a2a", width: 1 } },
                          ],
                          annotations: [
                            { x: 0.95, y: 0.95, xref: "paper", yref: "paper", text: "COMPRESSION (BUMP +)", showarrow: false, font: { color: "#ffffff18", size: 11, weight: "bold" } },
                            { x: 0.05, y: 0.05, xref: "paper", yref: "paper", text: "EXTENSION (REBOUND -)", showarrow: false, font: { color: "#ffffff18", size: 11, weight: "bold" } },
                          ],
                          margin: { ...DARK_BASE.margin, b: 60 },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Spring F–Displacement */}
                    <PlotBox>
                      <Plot
                        data={bFx(r, params, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Spring Force–Displacement (Hysteresis)", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Suspension Travel (mm)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Spring Force (N)", font: { color: "#94A3B8", size: 10 } } },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Instantaneous Power */}
                    <PlotBox>
                      <Plot
                        data={bPower(r, params, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Damper Power Dissipation", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Power (W)", font: { color: "#94A3B8", size: 10 } } },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* — TAB 3: PHASE SPACE — */}

                {(
                  <section
                    id="panel-qcar.panel.phase_space"
                    data-testid="qcar-panel-phase_space"
                    data-panel-state={visibility.shown.includes("qcar.panel.phase_space") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.phase_space")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-1 auto-rows-[400px] gap-px bg-[#181818] overflow-y-auto custom-scrollbar h-full">
                    {/* Phase portrait: body velocity vs displacement */}
                    <PlotBox>
                      <Plot
                        data={bPhaseS(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Phase Portrait — Sprung Mass", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "z_s (mm)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "ż_s (mm/s)", font: { color: "#94A3B8", size: 10 } } },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Phase portrait: wheel */}
                    <PlotBox>
                      <Plot
                        data={bPhaseU(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Phase Portrait — Unsprung Mass", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "z_u (mm)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "ż_u (mm/s)", font: { color: "#94A3B8", size: 10 } } },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* State-space eigenvalue info card */}
                    <PlotBox>
                      <div className="h-full p-5 flex flex-col justify-center gap-4">
                        <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">State-Space Summary (Coupled 4-State Eigenvalues)</p>
                        <div className="space-y-3 font-mono text-xs">
                          {stateSpaceRows(r).map(({ label, val, color }) => (
                            <div key={label} className="flex justify-between items-center border-b border-[#1a1a1a] pb-2">
                              <span className="text-zinc-300">{label}</span>
                              <span style={{ color }}>{val}</span>
                            </div>
                          ))}
                        </div>
                        <p className="text-xs text-zinc-400 mt-2">
                          Coupled 4-state eigenvalues from matrix A (matches MATLAB export; differs from uncoupled k_w/m_s preview above).
                        </p>
                      </div>
                    </PlotBox>

                    {/* Body accel vs susp travel cross-plot */}
                    <PlotBox>
                      <Plot
                        data={bComfortTravel(r, traces, deltaMode)}
                        layout={darkLayout({
                          title: { text: "Comfort–Travel Trade-off Space", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Susp. Travel (mm)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Body Accel (m/s²)", font: { color: "#94A3B8", size: 10 } } },
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* — TAB 4: PSD ANALYSIS — */}

                {psdData && (
                  <section
                    id="panel-qcar.panel.psd_analysis"
                    data-testid="qcar-panel-psd_analysis"
                    data-panel-state={visibility.shown.includes("qcar.panel.psd_analysis") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.psd_analysis")} h-full min-h-0`}
                  >
                  <div className="grid grid-cols-2 grid-rows-2 h-full gap-px bg-[#181818]">
                    {/* PSD of body acceleration */}
                    <PlotBox>
                      <Plot
                        data={bPSD(psdData, traces, deltaMode, r)}
                        layout={darkLayout({
                          title: { text: "PSD — Body Acceleration", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Frequency (Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log", range: [Math.log10(0.1), Math.log10(50)] },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "PSD ((m/s²)²/Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log" },
                          shapes: [
                            { type: "rect", x0: 1, x1: 1.5, y0: 0, y1: 1, yref: "paper", xref: "x",
                              fillcolor: "rgba(156,163,175,0.04)", line: { width: 0 } },
                          ],
                          annotations: [{ x: Math.log10(1.25), xref: "x", y: 0.95, yref: "paper",
                            text: "Ride band", showarrow: false, font: { color: "#C8F04B60", size: 9 } }],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* Transmissibility overlaid with frequency bands */}
                    <PlotBox>
                      <Plot
                        data={[
                          { x: r.freq_hz, y: r.transmissibility_body, type: "scatter", mode: "lines",
                            name: "Body TX", line: { color: "#C8F04B", width: 2 } },
                          { x: r.freq_hz, y: r.transmissibility_wheel, type: "scatter", mode: "lines",
                            name: "Wheel TX", line: { color: "#C8F04B", width: 1.5 } },
                        ]}
                        layout={darkLayout({
                          title: { text: "Transmissibility with ISO Bands", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Frequency (Hz)", font: { color: "#94A3B8", size: 10 } }, type: "log" },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "|H(jω)| (–)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "rect", x0: 1, x1: 2, y0: 0, y1: 1, yref: "paper", xref: "x", fillcolor: "rgba(156,163,175,0.04)", line: { width: 0 } },
                            { type: "rect", x0: 8, x1: 15, y0: 0, y1: 1, yref: "paper", xref: "x", fillcolor: "rgba(156,163,175,0.04)", line: { width: 0 } },
                          ],
                          annotations: [
                            { x: Math.log10(1.4), xref: "x", y: 0.92, yref: "paper", text: "Ride", showarrow: false, font: { color: "#C8F04B60", size: 9 } },
                            { x: Math.log10(11), xref: "x", y: 0.92, yref: "paper", text: "Wheel-hop", showarrow: false, font: { color: "#E5E7EB60", size: 9 } },
                          ],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>

                    {/* ISO 2631 comfort info table */}
                    <PlotBox>
                      <div className="h-full p-5 flex flex-col justify-center gap-3">
                        <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">ISO 2631-1 Assessment</p>
                        <div className="space-y-2">
                          {[
                            { range: "< 0.315",     label: "Not uncomfortable",       aw: r.rms_body_accel_wk },
                            { range: "0.315–0.63",  label: "Slightly uncomfortable",  aw: r.rms_body_accel_wk },
                            { range: "0.63–1.0",    label: "Fairly uncomfortable",    aw: r.rms_body_accel_wk },
                            { range: "1.0–2.0",     label: "Uncomfortable",           aw: r.rms_body_accel_wk },
                            { range: "> 2.0",       label: "Very uncomfortable",      aw: r.rms_body_accel_wk },
                          ].map(({ range, label }) => {
                            const limits = range === "< 0.315"
                              ? [0, 0.315] : range === "0.315–0.63"
                              ? [0.315, 0.63] : range === "0.63–1.0"
                              ? [0.63, 1.0] : range === "1.0–2.0"
                              ? [1.0, 2.0] : [2.0, 99];
                            const active = r.rms_body_accel_wk >= limits[0] && r.rms_body_accel_wk < limits[1];
                            return (
                              <div key={range}
                                className={`flex items-center justify-between px-3 py-2 rounded-lg border text-xs font-mono
                                  ${active ? "border-signal/40 bg-signal/5 text-signal" : "border-[#1e1e1e] text-zinc-300"}`}>
                                <span>{range} m/s²</span>
                                <span className={active ? "font-bold" : ""}>{label}</span>
                                {active && <RefreshCw size={11} className="text-signal" />}
                              </div>
                            );
                          })}
                        </div>
                        <div className="mt-2 pt-3 border-t border-[#1a1a1a] font-mono text-xs">
                          <div className="flex justify-between text-zinc-300">
                            <span>Raw RMS a_z</span>
                            <span className="text-white">{r.rms_body_accel.toFixed(4)} m/s²</span>
                          </div>
                          <div className="flex justify-between text-zinc-300 mt-1">
                            <span>Wk-weighted RMS</span>
                            <span className="text-signal">{(r.rms_body_accel_wk ?? 0).toFixed(4)} m/s²</span>
                          </div>
                        </div>
                      </div>
                    </PlotBox>

                    {/* Cumulative RMS vs time */}
                    <PlotBox>
                      <Plot
                        data={[{
                          x: r.time,
                          y: (() => {
                            // MIN-01: O(n) running sum instead of O(n²) nested reduce
                            const acc: number[] = [];
                            let sumSq = 0;
                            (r.ddz_s as number[]).forEach((v: number, i: number) => {
                              sumSq += v * v;
                              acc.push(Math.sqrt(sumSq / (i + 1)));
                            });
                            return acc;
                          })(),
                          type: "scatter", mode: "lines", name: "Cumulative RMS",
                          line: { color: "#E5E7EB", width: 2 },
                        }]}
                        layout={darkLayout({
                          title: { text: "Cumulative RMS Acceleration", font: { color: "#888", size: 11 } },
                          xaxis: { ...DARK_BASE.xaxis, title: { text: "Time (s)", font: { color: "#94A3B8", size: 10 } } },
                          yaxis: { ...DARK_BASE.yaxis, title: { text: "Cum. RMS (m/s²)", font: { color: "#94A3B8", size: 10 } } },
                          shapes: [
                            { type: "line", x0: 0, x1: 1, xref: "paper", y0: 0.315, y1: 0.315, line: { color: "rgba(156,163,175,0.3)", dash: "dot", width: 1 } },
                          ],
                        })}
                        useResizeHandler style={{ width: "100%", height: "100%" }}
                        config={{ responsive: true, displayModeBar: true }}
                      />
                    </PlotBox>
                  </div>
                  </section>
                )}

                {/* ── TAB 5: SMART ENGINEERING INSIGHTS ── */}

                {(
                  <section
                    id="panel-qcar.panel.smart_insights"
                    data-testid="qcar-panel-smart_insights"
                    data-panel-state={visibility.shown.includes("qcar.panel.smart_insights") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.smart_insights")} h-full min-h-0`}
                  >
                  <div className="p-4 h-full overflow-y-auto custom-scrollbar">
                    <SmartInsights 
                      result={r} 
                      onApplyRecommendation={(patch) => {
                        setParams(prev => ({ ...prev, ...patch }));
                        showToast("Applied recommended setup parameters!", "success");
                        setTimeout(() => {
                          document.getElementById("btn-run")?.click();
                        }, 300);
                      }}
                    />
                  </div>
                  </section>
                )}

                {/* ── TAB 6: PARAMETRIC SENSITIVITY ANALYSIS ── */}

                {(
                  <section
                    id="panel-qcar.panel.sensitivity"
                    data-testid="qcar-panel-sensitivity"
                    data-panel-state={visibility.shown.includes("qcar.panel.sensitivity") ? "shown" : "hidden"}
                    className={`${panelClassName(visibility, "qcar.panel.sensitivity")} h-full min-h-0`}
                  >
                  <div className="p-4 h-full overflow-y-auto custom-scrollbar">
                    <SensitivityTornado
                      payload={buildPayload()}
                      authHeader={authHeader}
                    />
                  </div>
                  </section>
                )}

              </div>

              {/* Wave 6: solver provenance Trust Badge (footer of the results view) */}
              <TrustBadge
                solverVersion={(results as any)?.solver_version}
                runId={(results as any)?.run_id}
                inputSha256={(results as any)?.input_sha256}
                className="px-1 pb-1"
              />
            </div>
          )}

          {/* V2 Damper Scope (replaces the unlit 2-DOF block car) and Ledger */}
          {hasResults && r && (
            <div className="space-y-3 shrink-0">
              <DamperScope
                palette={{ cloud: "#E5E7EB", loop: "#C8F04B", histogram: "#C8F04B" }}
                time={r.time}
                zS={r.z_s}
                zU={r.z_u}
                dzS={(r as any).dz_s}
                dzU={(r as any).dz_u}
                suspTravelM={r.susp_travel}
                energyJ={(r as any).work_loop_energy_J ?? null}
                damper={{
                  c: (simParams ?? params).c,
                  MR: (simParams ?? params).MR,
                  curve_v: (simParams ?? params).damper_curve_v,
                  curve_f: (simParams ?? params).damper_curve_f,
                }}
              />
              <LedgerDock rows={ledgerRows} caption="Quarter-car ledger" onPinnedChange={handlePinned} />
            </div>
          )}
        </div>
        <PanelChips
          panels={QCAR_PANELS}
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
    <Suspense
      fallback={
        <div className="h-full flex items-center justify-center text-zinc-300 text-sm">
          Loading simulation environment…
        </div>
      }
    >
      <SyncChartProvider>
        <QuarterCarDashboard />
      </SyncChartProvider>
    </Suspense>
  );
}
