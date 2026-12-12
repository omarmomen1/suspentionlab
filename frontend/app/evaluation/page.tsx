"use client";

import React, { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import { useAuth } from "../../contexts/AuthContext";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { useRouter } from "next/navigation";
import StudioCockpit, { CockpitNumber } from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { cockpitNumberIds, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { EVALUATION_INVENTORY, EVALUATION_NUMBERS, EVALUATION_PANELS } from "../../components/studio/inventories";
import VerdictRail from "../../components/v2/VerdictRail";
import {
  Clock,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  Gauge,
  Activity,
  Sliders,
  Play,
  RotateCcw,
  Sparkles,
  ArrowRight,
  TrendingDown,
  TrendingUp,
  FileText,
  Mail,
  HelpCircle,
  Database,
  ExternalLink,
  LogOut,
  Car,
  ChevronRight,
  Check,
  Target,
  Award,
  Info,
  PlusCircle,
  X,
  Layers,
  Compass,
  MessageSquare,
} from "lucide-react";

interface SetupItem {
  id: string;
  name: string;
  params: Record<string, number>;
  kpis: Record<string, number>;
  description?: string;
  specs?: Record<string, any>;
  deltas_vs_baseline?: Record<string, number>;
}

interface TelemetryPoint {
  time: number;
  vehicle_speed_kmh: number;
  lateral_accel_g: number;
  longitudinal_accel_g: number;
  steering_angle_deg: number;
  susp_travel_fl_mm: number;
  susp_travel_fr_mm: number;
  damper_velocity_fl_mms: number;
  damper_velocity_fr_mms: number;
  wheel_speed_fl_rpm: number;
  wheel_speed_fr_rpm: number;
  tire_load_fl_n: number;
  tire_load_fr_n: number;
  yaw_rate_degs: number;
}

interface TelemetryDataset {
  dataset_name: string;
  dataset_type: string;
  is_synthetic: boolean;
  evaluation_label: string;
  vehicle_ref: string;
  corner: string;
  duration_s: number;
  sample_rate_hz: number;
  total_samples: number;
  peak_metrics: Record<string, number>;
  channels: TelemetryPoint[];
}

interface InvestigationData {
  what_is_happening: {
    summary: string;
    description: string;
    severity: string;
  };
  evidence: {
    telemetry_source: string;
    peak_tire_load_variation_n: number;
    max_damper_velocity_mms: number;
    lateral_accel_rate_gs: number;
    transient_settle_delay_s: number;
    target_settle_s: number;
    channels_inspected: string[];
  };
  why: {
    root_cause: string;
    explanation: string;
  };
  what_should_we_test: string[];
}

interface WorkspaceData {
  trial: {
    trial_id: string;
    organization_id: string;
    status: string;
    is_expired: boolean;
    expires_at: string;
    days_remaining: number;
    simulation_run_limit: number;
    simulation_run_count: number;
    simulations_remaining: number;
    telemetry_storage_limit_bytes: number;
    telemetry_storage_used_bytes: number;
    vehicle_project_limit: number;
    vehicle_project_count: number;
    evaluation_title: string;
    contact_email?: string;
    day_number?: number;
    day_label?: string;
  };
  evaluation_labels?: {
    dataset: string;
    telemetry: string;
    demonstration: string;
  };
  vehicle: {
    id: string;
    car_ref: string;
    setup_ref: string;
    track_ref: string;
    base_params: Record<string, number>;
    specs?: Record<string, any>;
  };
  setups?: SetupItem[];
  telemetry_session: {
    id: string;
    name: string;
    summary: Record<string, any>;
  };
  telemetry_dataset?: TelemetryDataset;
  engineering_question: {
    id: string;
    title: string;
    question_text: string;
    severity: string;
    status: string;
    context: Record<string, any>;
  };
  investigation?: InvestigationData;
  baseline_simulation: {
    id: string;
    label: string;
    title: string;
    kpis: Record<string, number>;
  };
  experiment_history: Array<{
    id: string;
    simulation_run_id: string;
    created_at: string;
    hypothesis: string;
    improvements: Array<{ label: string; delta_pct: number; unit: string; reason: string }>;
    regressions: Array<{ label: string; delta_pct: number; unit: string; reason: string }>;
    reproducibility_hash: string;
    candidate_metrics: Record<string, number>;
  }>;
  checklist?: {
    items: {
      investigate_question: boolean;
      run_experiment: boolean;
      compare_setups: boolean;
      run_optimization: boolean;
      create_decision: boolean;
      try_own_question: boolean;
    };
    completed_count: number;
    total_count: number;
    is_all_completed: boolean;
    feedback_submitted: boolean;
  };
  feedback_submitted?: boolean;
}

export default function EvaluationPage() {
  const { user, loading: authLoading, logout, fetchWithAuth } = useAuth();
  const { vehicle: sharedVehicle } = useWorkspace();
  const router = useRouter();

  const [workspace, setWorkspace] = useState<WorkspaceData | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<
    "question" | "vehicle" | "experiment" | "optimize" | "decision" | "telemetry" | "simulate"
  >("question");

  // Setup Comparator state
  const [selectedSetupA, setSelectedSetupA] = useState<string>("Setup A — Baseline");
  const [selectedSetupB, setSelectedSetupB] = useState<string>("Setup B — High Roll Stiffness");

  // Editable setup parameters for solver
  const [params, setParams] = useState<Record<string, number>>({});
  const [simulating, setSimulating] = useState(false);
  const [simResult, setSimResult] = useState<Record<string, number> | null>(null);

  // Hero experiment state
  const [hypothesisText, setHypothesisText] = useState(
    "Increase front roll stiffness by 10% to evaluate roll angle control vs tire load variation tradeoff."
  );
  const [experimenting, setExperimenting] = useState(false);
  const [expError, setExpError] = useState<any>(null);

  // Pareto Optimizer state
  const [optimizing, setOptimizing] = useState(false);
  const [paretoData, setParetoData] = useState<any>(null);

  // Decision Workflow Demo state
  const [creatingDecision, setCreatingDecision] = useState(false);
  const [decisionRecord, setDecisionRecord] = useState<any>(null);
  const [decSetupName, setDecSetupName] = useState("");
  const [decKs, setDecKs] = useState("");
  const [decC, setDecC] = useState("");
  const [decArbF, setDecArbF] = useState("");
  const [decArbR, setDecArbR] = useState("");
  const [decReason, setDecReason] = useState("");
  const [decQuestionTitle, setDecQuestionTitle] = useState("");
  const [decTradeoffs, setDecTradeoffs] = useState<{ parameter: string; delta_pct: string; status: string }[]>([
    { parameter: "", delta_pct: "", status: "IMPROVEMENT" },
  ]);
  const [decisionFormError, setDecisionFormError] = useState<string | null>(null);

  // Custom Question Modal
  const [showCustomModal, setShowCustomModal] = useState(false);
  const [customQuestionTitle, setCustomQuestionTitle] = useState("");
  const [customQuestionText, setCustomQuestionText] = useState("");
  const [submittingCustomQ, setSubmittingCustomQ] = useState(false);
  const [customQuestionSeverity, setCustomQuestionSeverity] = useState("");

  // Telemetry time scrubber index
  const [telemetryIndex, setTelemetryIndex] = useState(37); // Peak transition point (~1.85s)

  // Limit Exceeded / Error state
  const [limitError, setLimitError] = useState<{
    limit_type?: string;
    what_limit_was_reached: string;
    current_usage: Record<string, any>;
    what_remains_available: string[];
    how_to_request_continuation: string;
  } | null>(null);

  // Customer discovery feedback state
  const [feedbackValuable, setFeedbackValuable] = useState("");
  const [feedbackPrevented, setFeedbackPrevented] = useState("");
  const [submittingFeedback, setSubmittingFeedback] = useState(false);
  const [feedbackSuccess, setFeedbackSuccess] = useState(false);

  // Non-sensitive product analytics event tracker
  const trackEvent = useCallback(
    async (eventName: string, properties?: Record<string, any>) => {
      try {
        await fetchWithAuth("/api/v1/trials/events", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ event_name: eventName, properties }),
        });
      } catch (err) {
        // Non-blocking analytics
      }
    },
    [fetchWithAuth]
  );

  const getStageLabel = (tab: string) => {
    switch (tab) {
      case "question":
        return "1 / 6 — Engineering Question";
      case "telemetry":
        return "2 / 6 — Telemetry Evidence";
      case "experiment":
        return "3 / 6 — Hypothesis Experiment";
      case "vehicle":
        return "4 / 6 — Multi-Setup Comparison";
      case "optimize":
        return "5 / 6 — Pareto Optimization";
      case "decision":
        return "6 / 6 — Decision Workflow";
      case "simulate":
        return "Deep Dive — Quarter-Car ODE Solver";
      default:
        return "1 / 6 — Engineering Question";
    }
  };

  const fetchWorkspace = useCallback(async () => {
    try {
      const res = await fetchWithAuth("/api/v1/trials/workspace");
      if (res.ok) {
        const data: WorkspaceData = await res.json();
        setWorkspace(data);
        if (data.vehicle?.base_params) {
          setParams(data.vehicle.base_params);
        }
        if (data.baseline_simulation?.kpis) {
          setSimResult((prev) => prev ?? data.baseline_simulation.kpis);
        }
        if (data.feedback_submitted || data.checklist?.feedback_submitted) {
          setFeedbackSuccess(true);
        }
        if (data.trial?.is_expired) {
          setLimitError({
            what_limit_was_reached: "7-Day Evaluation Period Expired",
            current_usage: {
              simulations_used: data.trial.simulation_run_count,
              simulations_limit: data.trial.simulation_run_limit,
              days_remaining: 0,
              expires_at: data.trial.expires_at,
            },
            what_remains_available: [
              "Read-only workspace access",
              "Review previous simulation results and KPIs",
              "Inspect telemetry sessions and correlation reports",
              "Export existing engineering summaries and datasets",
            ],
            how_to_request_continuation:
              "Contact enterprise@suspensionlab.pro or visit https://suspensionlab.pro/pricing to extend your evaluation or activate PRO Enterprise.",
          });
        }
      } else if (res.status === 403) {
        const errJson = await res.json().catch(() => ({}));
        if (errJson.detail && errJson.detail.error === "TRIAL_LIMIT_EXCEEDED") {
          setLimitError(errJson.detail);
        }
      }
    } catch (err) {
      console.error("Failed loading evaluation workspace:", err);
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.push("/auth/login");
      return;
    }
    fetchWorkspace();
    trackEvent("evaluation_started");
  }, [user, authLoading, router, fetchWorkspace, trackEvent]);

  // Submit Customer Discovery Feedback
  const handleSubmitFeedback = async () => {
    if (!feedbackValuable.trim() && !feedbackPrevented.trim()) return;
    setSubmittingFeedback(true);
    try {
      const res = await fetchWithAuth("/api/v1/trials/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          most_valuable_part: feedbackValuable,
          prevented_more_use: feedbackPrevented,
        }),
      });
      if (res.ok) {
        setFeedbackSuccess(true);
        await fetchWorkspace();
        trackEvent("feedback_submitted");
      }
    } catch (err) {
      console.error("Feedback submit error:", err);
    } finally {
      setSubmittingFeedback(false);
    }
  };

  // Run Real Quarter-Car Simulation
  const handleRunSimulation = async () => {
    setSimulating(true);
    setLimitError(null);
    try {
      const res = await fetchWithAuth("/api/v1/trials/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ params }),
      });
      if (res.ok) {
        const data = await res.json();
        await fetchWorkspace();
        setSimResult(data.kpis);
      } else if (res.status === 403) {
        const err = await res.json();
        if (err.detail && err.detail.error === "TRIAL_LIMIT_EXCEEDED") {
          setLimitError(err.detail);
        }
      }
    } catch (err) {
      console.error("Simulation failed:", err);
    } finally {
      setSimulating(false);
    }
  };

  // Run Real Hero Experiment
  const handleRunExperiment = async () => {
    const kArbF = workspace?.vehicle?.base_params?.k_arb_f;
    if (!Number.isFinite(kArbF)) {
      setExpError("Cannot run the prepared experiment: the active vehicle has no base k_arb_f, and we will not invent one. Load a vehicle with base parameters first.");
      return;
    }
    setExperimenting(true);
    setExpError(null);
    setLimitError(null);
    try {
      const res = await fetchWithAuth("/api/v1/trials/experiment", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: workspace?.engineering_question?.title,
          hypothesis: hypothesisText,
          parent_setup: workspace?.vehicle?.base_params,
          parameter_changes: { k_arb_f: (workspace?.vehicle?.base_params?.k_arb_f as number) * 1.1 },
        }),
      });
      if (res.ok) {
        await fetchWorkspace();
      } else if (res.status === 403) {
        const err = await res.json();
        if (err.detail && err.detail.error === "TRIAL_LIMIT_EXCEEDED") {
          setLimitError(err.detail);
        } else {
          setExpError(err.detail || "Experiment failed");
        }
      } else {
        const err = await res.json();
        setExpError(err.detail || "Experiment execution failed");
      }
    } catch (err: any) {
      setExpError(err.message);
    } finally {
      setExperimenting(false);
    }
  };

  // Run Real Multi-Objective Pareto Optimization
  const handleRunParetoOptimization = async () => {
    setOptimizing(true);
    setLimitError(null);
    try {
      const res = await fetchWithAuth("/api/v1/trials/optimize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          param_ranges: {
            k_s: [25000.0, 45000.0],
            c: [1200.0, 2600.0],
          },
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setParetoData(data);
        await fetchWorkspace();
      } else if (res.status === 403) {
        const err = await res.json();
        if (err.detail && err.detail.error === "TRIAL_LIMIT_EXCEEDED") {
          setLimitError(err.detail);
        }
      }
    } catch (err) {
      console.error("Pareto optimization failed:", err);
    } finally {
      setOptimizing(false);
    }
  };

  // Create Formal Engineering Decision (Decision Workflow Demo).
  // The record carries only what the user typed; empty required fields refuse.
  const handleCreateDecision = async () => {
    const setupName = decSetupName.trim();
    const reason = decReason.trim();
    const questionTitle = workspace?.engineering_question?.title || decQuestionTitle.trim();
    const params: Record<string, number> = {};
    const rawParams: [string, string][] = [["k_s", decKs], ["c", decC], ["k_arb_f", decArbF], ["k_arb_r", decArbR]];
    for (const [key, raw] of rawParams) {
      const v = parseFloat(raw);
      if (raw.trim() !== "" && Number.isFinite(v)) params[key] = v;
    }
    const tradeoffs = decTradeoffs
      .filter((t) => t.parameter.trim() !== "" && t.delta_pct.trim() !== "")
      .map((t) => ({ parameter: t.parameter.trim(), delta_pct: parseFloat(t.delta_pct), status: t.status }));
    if (!questionTitle) {
      setDecisionFormError("Enter the question this decision answers.");
      return;
    }
    if (!setupName || !reason || Object.keys(params).length === 0) {
      setDecisionFormError("Setup name, at least one parameter value, and a justification are required - the record only stores what you enter.");
      return;
    }
    if (tradeoffs.length === 0) {
      setDecisionFormError("Add at least one tradeoff (parameter and delta %) - a decision without its tradeoffs is not audit-defensible.");
      return;
    }
    setDecisionFormError(null);
    setCreatingDecision(true);
    setLimitError(null);
    try {
      const res = await fetchWithAuth("/api/v1/trials/decision", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: questionTitle,
          context: {
            vehicle: workspace?.vehicle?.car_ref ?? null,
            track: workspace?.vehicle?.track_ref ?? null,
          },
          selected_option: { setup_name: setupName, params },
          reason,
          tradeoffs,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setDecisionRecord(data);
      } else if (res.status === 403) {
        const err = await res.json();
        if (err.detail && err.detail.error === "TRIAL_LIMIT_EXCEEDED") {
          setLimitError(err.detail);
        }
      } else {
        const err = await res.json().catch(() => ({}));
        setDecisionFormError(typeof err.detail === "string" ? err.detail : "Decision creation failed.");
      }
    } catch (err) {
      console.error("Decision creation failed:", err);
      setDecisionFormError("Decision creation failed.");
    } finally {
      setCreatingDecision(false);
    }
  };

  // Submit Custom Question
  const handleCreateCustomQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customQuestionTitle.trim() || customQuestionText.trim().length < 10) return;
    setSubmittingCustomQ(true);
    try {
      const res = await fetchWithAuth("/api/v1/trials/questions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: customQuestionTitle,
          question_text: customQuestionText.trim(),
          ...(customQuestionSeverity ? { severity: customQuestionSeverity } : {}),
        }),
      });
      if (res.ok) {
        setShowCustomModal(false);
        setCustomQuestionTitle("");
        setCustomQuestionText("");
        await fetchWorkspace();
        setActiveTab("question");
      }
    } catch (err) {
      console.error("Custom question failed:", err);
    } finally {
      setSubmittingCustomQ(false);
    }
  };

  const layers = useStudioLayers("evaluation");

  if (loading || authLoading) {
    return (
      <div className="min-h-screen bg-[#0a0a0c] text-white flex items-center justify-center pt-16">
        <div className="flex flex-col items-center gap-3">
          <div className="w-8 h-8 border-2 border-signal border-t-transparent rounded-full animate-spin"></div>
          <p className="text-xs text-gray-400 font-sans leading-relaxed">Loading Formula Student Evaluation Garage…</p>
        </div>
      </div>
    );
  }

  const trial = workspace?.trial;
  // The evaluation includes one vehicle. Both the cockpit row and the line under it read the
  // same two values, so they cannot disagree.
  const vehicleProjectLimit = trial?.vehicle_project_limit;
  const includesVehicle = typeof vehicleProjectLimit === "number" && vehicleProjectLimit > 0;
  // Whether the included vehicle is still there to take, using the backend's own arithmetic
  // (Trial.to_dict: limit minus the projects already counted). The sentence below follows this
  // number rather than assuming the slot is free or spent, so it cannot promise a vehicle the
  // account cannot add, and it stops telling a new user the seeded setup is their only option
  // as soon as there is a slot of their own.
  const vehicleSlotsFree =
    typeof vehicleProjectLimit === "number" && typeof trial?.vehicle_project_count === "number"
      ? Math.max(0, vehicleProjectLimit - trial.vehicle_project_count)
      : null;
  const vehicleNote =
    vehicleSlotsFree === null
      ? "Your evaluation includes one vehicle. Open a seeded setup and enter your own numbers in it."
      : vehicleSlotsFree > 0
        ? "One vehicle on your evaluation, and it can be yours: add your own car, or open a seeded setup and start from its numbers."
        : "Your evaluation includes one vehicle, and a seeded setup is using it. Enter your own numbers in that setup.";
  const isExpired = trial?.is_expired || false;
  const simsUsed = trial?.simulation_run_count ?? 0;
  const simsLimit = trial?.simulation_run_limit ?? 50;
  const daysLeft = trial?.days_remaining ?? 0;
  // A FREE account with no trial record has no evaluation workspace at all: the
  // numbers below have nothing to describe, so the page says so instead of
  // rendering a limit it invented.
  const isFreeAccount = (user?.plan || "").toUpperCase() === "FREE";
  const noTrialFreeAccount = !trial && isFreeAccount;
  // The studio strip below used to claim an Enterprise-identical licence and a 50-run
  // quota for every account, including one with neither. Say what each state actually has.
  const planUpper = (user?.plan || "").toUpperCase();
  const hasLicence = ["PRO", "TEAM", "ENTERPRISE"].includes(planUpper);
  // A lapsed payment is not a licence and not a trial. Neither "needs a licence" nor
  // "access continues" is true to say here, so the strip states the plan needs
  // attention and leaves whether runs work to Billing and the policy decision.
  const planNeedsAttention = planUpper === "PAST_DUE";
  const studioScope =
    trial && !isExpired
      ? {
          headline: "Full Application Studios, identical to Enterprise License",
          meta: `Formula Student EV Pre-loaded | ${Math.max(0, simsLimit - simsUsed)} of ${simsLimit} evaluation runs left`,
        }
      : hasLicence
        ? {
            headline: "Full Application Studios, included in your licence",
            meta: "Formula Student EV Pre-loaded | Usage governed by your plan",
          }
        : planNeedsAttention
          ? {
              headline: "Studio access: your plan needs attention",
              meta: "Plan status: past due | Check Billing for the current state of this account",
            }
            : {
              headline: "Studio preview",
              meta: "Formula Student EV Pre-loaded | Solver runs need an evaluation or a licence",
            };

  const setups = workspace?.setups || [];
  const setupA = setups.find((s) => s.name === selectedSetupA) || setups[0];
  const setupB = setups.find((s) => s.name === selectedSetupB) || setups[1] || setups[0];
  const telemData = workspace?.telemetry_dataset?.channels || [];
  const currentTelemPoint = telemData[telemetryIndex] || telemData[0];
  const investigation = workspace?.investigation;

  const TAB_TO_PANEL: Record<string, string> = {
    question: "evaluation.panel.question",
    vehicle: "evaluation.panel.vehicle",
    experiment: "evaluation.panel.experiment",
    optimize: "evaluation.panel.optimize",
    decision: "evaluation.panel.decision",
    telemetry: "evaluation.panel.telemetry",
    simulate: "evaluation.panel.simulate",
  };
  const activePanel = TAB_TO_PANEL[activeTab] ?? "evaluation.panel.question";
  const visibility = panelVisibility(layers.mode, EVALUATION_PANELS, layers.pinned, activePanel);
  const showPanel = (panelId: string) => {
    const tab = Object.keys(TAB_TO_PANEL).find((k) => TAB_TO_PANEL[k] === panelId);
    if (tab) setActiveTab(tab as "question");
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("resize"));
    }
  };

  const stageFull = getStageLabel(activeTab);
  const stageShort = activeTab === "simulate" ? "ODE" : stageFull.split(" — ")[0];
  const checklistDone = workspace?.checklist?.completed_count ?? 0;

  const cockpitStatus = isExpired
    ? { label: "EXPIRED", tone: "bad" as const }
    : limitError
      ? { label: "LIMIT REACHED", tone: "warn" as const }
      : trial && daysLeft < 2.0
        ? { label: "ENDING SOON", tone: "warn" as const }
        : { label: !trial ? "STANDARD" : "ACTIVE", tone: "ok" as const };

  const numberValue = (id: string): CockpitNumber | null => {
    switch (id) {
      case "evaluation.number.days_left":
        return {
          id,
          label: "Days Remaining",
          value: !trial ? "Not available" : `${daysLeft}`,
          tone: !trial ? "plain" : daysLeft < 2 ? "warn" : "ok",
        };
      case "evaluation.number.simulations":
        // No trial record means there is no run budget to report. Printing 0 of a
        // hardcoded 50 described a meter that did not exist.
        return {
          id,
          label: "Simulations Left",
          value: !trial ? "Not available" : `${Math.max(0, simsLimit - simsUsed)} / ${simsLimit}`,
          tone: !trial ? "plain" : simsUsed >= simsLimit ? "bad" : "ok",
        };
      case "evaluation.number.checklist":
        return {
          id,
          label: "Checklist",
          value: `${checklistDone} / 6`,
          tone: checklistDone >= 6 ? "ok" : "plain",
        };
      case "evaluation.number.stage":
        return { id, label: "Current Stage", value: stageShort, hint: stageFull, tone: "plain" };
      case "evaluation.number.storage":
        return { id, label: "Telemetry Storage Used", value: "Not available", tone: "plain" };
      case "evaluation.number.projects": {
        // The evaluation includes a vehicle, and the seeded setup is it, so this row must not
        // tell a new user the account has none. The note is new frontend copy for this screen:
        // it is not a mirror of a backend string, because no backend string says this.
        return {
          id,
          label: "Vehicle Projects",
          value: includesVehicle ? `${vehicleProjectLimit} included` : "Not available",
          hint: includesVehicle ? vehicleNote : undefined,
          tone: "plain",
        };
      }
      default:
        return null;
    }
  };
  const cockpitNumbers = cockpitNumberIds(EVALUATION_NUMBERS, layers.pinned)
    .map(numberValue)
    .filter((n): n is CockpitNumber => Boolean(n));

  const numOrNull = (v: number | null | undefined, digits = 1): string | null =>
    v == null || !Number.isFinite(v) ? null : v.toFixed(digits);
  const row = (label: string, value: string | null | undefined, unit?: string) =>
    value == null || value === "" ? null : { label, value, ...(unit ? { unit } : {}) };
  const simKpiRows = simResult
    ? Object.entries(simResult)
        .slice(0, 6)
        .map(([k, v]) => row(k.replace(/_/g, " "), typeof v === "number" ? v.toFixed(3) : String(v)))
    : [];
  const evaluationNumbersRows = [
    row(
      "Trial status",
      !trial
        ? "Standard Workspace"
        : isExpired
          ? "Trial expired"
          : `${workspace?.trial?.day_label || `Day ${Math.min(7, Math.max(1, 8 - Math.ceil(daysLeft)))} of 7`}${daysLeft > 0 ? ` (${daysLeft} days left)` : ""}`,
    ),
    row(
      "Simulations remaining",
      !trial ? "Not available" : `${Math.max(0, simsLimit - simsUsed)} / ${simsLimit}`,
    ),
    row("Checklist", `${checklistDone} / 6 completed`),
    row("Current stage", stageFull),
    row("Vehicle", workspace?.vehicle?.car_ref || sharedVehicle?.name || "No active vehicle"),
    row("Track", workspace?.vehicle?.track_ref ?? null),
    row("Question severity", workspace?.engineering_question?.severity ?? null),
    row("Question status", workspace?.engineering_question?.status ?? null),
    row("Telemetry session", workspace?.telemetry_session?.name ?? null),
    row("Tire load spike", investigation ? numOrNull(investigation.evidence.peak_tire_load_variation_n, 0) : null, "N"),
    row("Peak damper velocity", investigation ? numOrNull(investigation.evidence.max_damper_velocity_mms, 0) : null, "mm/s"),
    row("Lat accel ramp rate", investigation ? numOrNull(investigation.evidence.lateral_accel_rate_gs, 2) : null, "G/s"),
    row(
      "Settle delay vs target",
      investigation
        ? `${investigation.evidence.transient_settle_delay_s}s / ${investigation.evidence.target_settle_s}s`
        : null,
    ),
    ...simKpiRows,
    row("Feedback", feedbackSuccess ? "Submitted" : "Not submitted"),
  ].filter((r): r is { label: string; value: string; unit?: string } => r !== null);

  if (isExpired) {
    return (
      <div className="min-h-screen bg-[#0a0a0c] text-white p-6 md:p-12 flex flex-col justify-center items-center">
        <div className="w-full max-w-2xl space-y-6">
          <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-2xl w-fit mx-auto text-red-400">
            <Clock size={44} />
          </div>

          <div className="text-center space-y-2">
            <h1 className="text-3xl font-extrabold text-white">Evaluation Expired</h1>
            <p className="text-sm text-gray-300">
              Your evaluation data is preserved according to the trial policy.
            </p>
            <div className="pt-3">
              <a
                href="mailto:enterprise@suspensionlab.pro?subject=Trial%20Extension%20Request"
                className="inline-flex items-center gap-2 px-6 py-3 bg-signal text-carbon font-extrabold text-xs sm:text-sm rounded-xl hover:brightness-110 shadow-lg shadow-signal/20 cursor-pointer"
              >
                REQUEST EXTENDED EVALUATION
              </a>
            </div>
          </div>

          {/* 4 Required Sections Breakdown */}
          <div
            role="alert"
            className="p-6 bg-[#111114] border-2 border-red-500/40 rounded-2xl space-y-4 text-xs"
          >
            <div>
              <div className="text-xs font-mono uppercase tracking-wider text-red-400 font-bold">
                Evaluation Policy Limit Reached
              </div>
              <h2 className="text-lg font-bold text-white mt-0.5">
                {limitError?.what_limit_was_reached || "7-Day Evaluation Period Expired"}
              </h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-3 border-t border-red-500/20 font-sans">
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#222]">
                <div className="text-gray-400 font-bold uppercase tracking-wider text-xs mb-2 flex items-center gap-1.5">
                  <Gauge size={12} className="text-signal" /> CURRENT USAGE
                </div>
                <div className="space-y-1 font-mono text-gray-300">
                  <div>Simulations: <span className="font-bold text-white">{simsUsed} / {simsLimit}</span></div>
                  <div>Days Left: <span className="font-bold text-white">{daysLeft}</span></div>
                  <div>Status: <span className="font-bold text-red-400 uppercase">EXPIRED</span></div>
                </div>
              </div>

              <div className="bg-[#17171b] p-3 rounded-xl border border-[#222]">
                <div className="text-gray-400 font-bold uppercase tracking-wider text-xs mb-2 flex items-center gap-1.5">
                  <CheckCircle2 size={12} className="text-signal" /> WHAT REMAINS AVAILABLE
                </div>
                <ul className="space-y-1 text-gray-300 list-disc list-inside">
                  {(limitError?.what_remains_available || [
                    "Read-only workspace access",
                    "Review previous simulation results and KPIs",
                    "Inspect telemetry sessions and correlation reports",
                    "Export existing engineering summaries and datasets",
                  ]).map((item, idx) => (
                    <li key={idx} className="truncate">{item}</li>
                  ))}
                </ul>
              </div>

              <div className="bg-[#17171b] p-3 rounded-xl border border-[#222]">
                <div className="text-gray-400 font-bold uppercase tracking-wider text-xs mb-2 flex items-center gap-1.5">
                  <Mail size={12} className="text-signal" /> HOW TO REQUEST CONTINUATION
                </div>
                <p className="text-gray-300 leading-relaxed">
                  {limitError?.how_to_request_continuation ||
                    "Contact enterprise@suspensionlab.pro to extend your evaluation."}
                </p>
                <div className="mt-2 text-signal font-mono text-xs font-bold">
                  enterprise@suspensionlab.pro
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <StudioCockpit
      pageId="evaluation"
      title="7-Day Engineering Evaluation"
      subtitle="SuspensionLab PRO evaluation workspace: Investigate, Experiment, Compare, Optimize, Decide"
      methodLabel="Formula Student EV"
      status={cockpitStatus}
      numbers={cockpitNumbers}
      primaryAction={{
        label: "Start Engineering Investigation",
        onClick: () => {
          setActiveTab("question");
          trackEvent("question_opened", { question_id: workspace?.engineering_question?.id });
          showPanel("evaluation.panel.question");
        },
      }}
      secondaryActions={
        <>
          <button
            type="button"
            onClick={() => setShowCustomModal(true)}
            className="inline-flex items-center gap-1.5 rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-zinc-200 hover:border-signal hover:text-signal"
          >
            <PlusCircle size={11} className="text-signal" />
            Try Your Own Question
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab("vehicle");
              trackEvent("explore_platform");
              showPanel("evaluation.panel.vehicle");
            }}
            className="inline-flex items-center gap-1.5 rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-zinc-200 hover:border-signal hover:text-signal"
          >
            <Compass size={11} className="text-signal" />
            Explore the Platform
          </button>
          <button
            type="button"
            onClick={() => logout()}
            title="Sign Out"
            className="inline-flex items-center gap-1.5 rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-zinc-400 hover:border-signal hover:text-signal"
          >
            <LogOut size={11} />
            Sign Out
          </button>
        </>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          {includesVehicle && (
            <p
              data-testid="evaluation-vehicle-note"
              className="px-1 text-xs leading-relaxed text-gray-400"
            >
              {vehicleNote}
            </p>
          )}
          <VerdictRail
            status={
              isExpired ? "FAILED" : limitError ? "WARNING" : checklistDone >= 6 ? "VERIFIED" : null
            }
            statusLabel={
              isExpired
                ? "TRIAL EXPIRED"
                : limitError
                  ? "LIMIT REACHED"
                  : checklistDone >= 6
                    ? "EVALUATION COMPLETE"
                    : undefined
            }
            solverVersion="Quarter-Car ODE (scipy solve_ivp)"
            runId={workspace?.experiment_history?.[0]?.simulation_run_id ?? null}
            heroes={[
              { label: "Days Left", value: !trial ? null : daysLeft },
              { label: "Simulations Left", value: !trial ? "Not available" : `${Math.max(0, simsLimit - simsUsed)} / ${simsLimit}` },
              { label: "Checklist", value: `${checklistDone} / 6` },
            ]}
          />
          <StudioCard title="Evaluation status" testId="evaluation-status">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Trial status</dt>
                <dd className="truncate font-mono text-gray-100">
                  {!trial
                    ? "Standard Workspace"
                    : isExpired
                      ? "Trial expired"
                      : `${workspace?.trial?.day_label || `Day ${Math.min(7, Math.max(1, 8 - Math.ceil(daysLeft)))} of 7`}${daysLeft > 0 ? ` (${daysLeft} days left)` : ""}`}
                </dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Simulations</dt>
                <dd className="font-mono text-gray-100">
                  {!trial ? "Not available" : `${Math.max(0, simsLimit - simsUsed)} / ${simsLimit} remaining`}
                </dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Active vehicle</dt>
                <dd className="text-right font-mono text-gray-100 break-words">
                  {workspace?.vehicle?.car_ref || sharedVehicle?.name || "No active vehicle"}
                </dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Current stage</dt>
                <dd className="text-right font-mono text-signal break-words">{stageFull}</dd>
              </div>
            </dl>
          </StudioCard>
          <StudioCard title="Active engineering question" testId="evaluation-question">
            <div className="space-y-2 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                {workspace?.engineering_question?.severity && (
                  <span className="rounded border border-red-500/40 bg-red-950/60 px-2 py-0.5 font-mono text-xs font-bold text-red-300">
                    SEVERITY: {workspace.engineering_question.severity}
                  </span>
                )}
                {workspace?.vehicle?.track_ref && (
                  <span className="rounded border border-hairline bg-carbon px-2 py-0.5 font-mono text-xs text-zinc-300">
                    {workspace.vehicle.track_ref}
                  </span>
                )}
              </div>
              <p className="font-bold text-white">
                {workspace?.engineering_question?.title ?? "Engineering question not available"}
              </p>
            </div>
          </StudioCard>
        </>
      }
      numbersColumn={{
        rows: evaluationNumbersRows,
        allInputs: (
          <div className="space-y-2.5">
            <div className="font-mono text-xs font-bold uppercase tracking-wider text-zinc-400">
              Quarter-Car ODE Solver
            </div>
            <p className="text-xs text-gray-400">
              Transient quarter-car 2-DOF solver over a high-speed turn-in disturbance. Results land in the
              Quarter-Car ODE Solver panel.
            </p>
            <div className="space-y-2 text-xs">
              <div>
                <label className="mb-1 block text-gray-400">Spring Rate k_s (N/m)</label>
                <input
                  type="number"
                  value={params.k_s || 35000}
                  onChange={(e) => setParams({ ...params, k_s: parseFloat(e.target.value) })}
                  className="w-full rounded border border-hairline bg-carbon px-2.5 py-1.5 font-mono text-white"
                />
              </div>
              <div>
                <label className="mb-1 block text-gray-400">Damper Damping c (Ns/m)</label>
                <input
                  type="number"
                  value={params.c || 1800}
                  onChange={(e) => setParams({ ...params, c: parseFloat(e.target.value) })}
                  className="w-full rounded border border-hairline bg-carbon px-2.5 py-1.5 font-mono text-white"
                />
              </div>
            </div>
            <button
              type="button"
              onClick={handleRunSimulation}
              disabled={simulating || !trial || isExpired || simsUsed >= simsLimit}
              className="w-full rounded border border-signal bg-signal py-2 font-mono text-xs font-bold text-carbon hover:bg-[#d6f56e] disabled:border-white/15 disabled:bg-white/10 disabled:text-zinc-400"
            >
              {simulating ? "Executing ODE Solution..." : "Run Simulation"}
            </button>
          </div>
        ),
      }}
      footer={{
        build: "Trials API / Quarter-Car ODE (scipy solve_ivp)",
        inputHash: null,
        runAt: null,
        acceptance: null,
      }}
      inventory={EVALUATION_INVENTORY}
    >
      <div className="flex flex-col gap-3 p-3">
        {/* Expiration warning (fewer than 2 days remaining): neutral caution treatment, no hue. */}
        {trial && daysLeft < 2.0 && !isExpired && (
          <div
            role="alert"
            className="flex flex-col justify-between gap-3 rounded border border-zinc-500/40 bg-panel p-4 sm:flex-row sm:items-center"
          >
            <div className="flex items-center gap-3">
              <div className="shrink-0 rounded border border-zinc-600/40 bg-white/5 p-2 text-zinc-300">
                <AlertTriangle size={20} />
              </div>
              <div>
                <div className="text-xs font-bold uppercase tracking-wider text-zinc-100">
                  Evaluation Ending Soon, fewer than 2 days remaining
                </div>
                <p className="mt-0.5 text-xs text-zinc-300">
                  {daysLeft} days remaining. Your evaluation data and provenance ledger will be preserved according to the trial policy.
                </p>
              </div>
            </div>
            <a
              href="mailto:enterprise@suspensionlab.pro?subject=Trial%20Extension%20Request"
              className="shrink-0 cursor-pointer self-start rounded border border-signal bg-signal px-4 py-2 text-xs font-bold text-carbon hover:bg-[#d6f56e] sm:self-auto"
            >
              REQUEST EXTENDED EVALUATION
            </a>
          </div>
        )}

        {!trial && (
          <div role="status" className="rounded border-2 border-hairline bg-panel p-4">
            <div className="font-mono text-xs font-bold uppercase tracking-wider text-gray-400">
              No evaluation trial on this account
            </div>
            <p className="mt-1 text-sm text-zinc-300">
              {noTrialFreeAccount
                ? "This is a Free account with no 7-day evaluation, so there is no run budget to show and the solver buttons are disabled. A 7-day evaluation carries 50 solver runs; a licence unlocks the solver outright."
                : planNeedsAttention
                  ? "This account has no evaluation trial, and its plan needs attention, so there is no run budget to show here. Check Billing for the current state of this account."
                  : "This account runs on its licence, not on an evaluation trial, so there is no trial run budget to show here. Solver runs are governed by your plan."}
            </p>
            <div className="mt-2 flex flex-wrap gap-3 text-xs">
              <a href="/pricing" className="font-semibold text-signal hover:underline">
                See the 7-day evaluation and PRO
              </a>
              <a href="https://suspensionlab.pro/pricing" className="font-semibold text-signal hover:underline">
                Pricing page
              </a>
            </div>
          </div>
        )}

        {/* Limit reached or expired notification banner */}
        {limitError && (
          <div
            role="alert"
            className="rounded border-2 border-red-500/50 bg-panel p-6"
          >
            <div className="flex items-start gap-4">
              <div className="mt-0.5 shrink-0 rounded border border-red-500/40 bg-red-500/20 p-2.5">
                <AlertTriangle className="text-red-400" size={24} />
              </div>
              <div className="flex-1 space-y-4">
                <div>
                  <div className="font-mono text-xs font-bold uppercase tracking-wider text-red-400">
                    Evaluation Policy Limit Reached
                  </div>
                  <h2 className="mt-0.5 text-lg font-bold text-white">
                    {limitError.what_limit_was_reached}
                  </h2>
                </div>

                <div className="grid grid-cols-1 gap-4 border-t border-red-500/20 pt-2 text-xs md:grid-cols-3">
                  <div className="rounded border border-hairline bg-carbon p-3.5">
                    <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-gray-400">
                      <Gauge size={12} className="text-signal" /> CURRENT USAGE
                    </div>
                    <div className="space-y-1 font-mono text-zinc-300">
                      {limitError.limit_type === "NO_TRIAL_OR_LICENSE" ? (
                        <div>No trial and no licence on this account</div>
                      ) : (
                        <div>
                          Simulations:{" "}
                          <span className="font-bold text-white">
                            {limitError.current_usage?.simulations_used ?? simsUsed} /{" "}
                            {limitError.current_usage?.simulations_limit ?? simsLimit}
                          </span>
                        </div>
                      )}
                      <div>
                        Days Left:{" "}
                        <span className="font-bold text-white">
                          {limitError.current_usage?.days_remaining ?? daysLeft}
                        </span>
                      </div>
                      <div>
                        Status:{" "}
                        <span className="font-bold uppercase text-red-400">{isExpired ? "EXPIRED" : "ACTIVE"}</span>
                      </div>
                    </div>
                  </div>

                  <div className="rounded border border-hairline bg-carbon p-3.5">
                    <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-gray-400">
                      <CheckCircle2 size={12} className="text-signal" /> WHAT REMAINS AVAILABLE
                    </div>
                    <ul className="list-inside list-disc space-y-1 text-zinc-400">
                      {(limitError.what_remains_available || []).map((item, idx) => (
                        <li key={idx} className="truncate">
                          {item}
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="flex flex-col justify-between rounded border border-hairline bg-carbon p-3.5">
                    <div>
                      <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-gray-400">
                        <ExternalLink size={12} className="text-signal" /> HOW TO REQUEST CONTINUATION
                      </div>
                      <p className="text-xs leading-relaxed text-zinc-400">
                        {limitError.how_to_request_continuation}
                      </p>
                    </div>
                    <div className="mt-3 flex gap-2">
                      <a
                        href="mailto:enterprise@suspensionlab.pro?subject=SuspensionLab%20PRO%20Evaluation%20Continuation"
                        className="flex items-center gap-1.5 rounded bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:bg-[#d6f56e]"
                      >
                        <Mail size={12} /> Contact Engineering Team
                      </a>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Guided hero workflow (10-minute evaluation path) */}
        <div className="rounded border border-hairline bg-panel p-4">
          <div className="mb-3 flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2">
              <span className="rounded bg-signal px-2 py-0.5 text-xs font-extrabold uppercase tracking-wider text-carbon">
                TRY THIS FIRST
              </span>
              <span className="text-xs font-bold text-white">10-Minute Formula Student Evaluation Path</span>
            </div>
            <span className="font-mono text-xs text-zinc-400">Click any stage to inspect real backend state</span>
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            {[
              { key: "question", step: "1. QUESTION", desc: "Hero Question & Cause", icon: Target, isDone: Boolean(workspace?.checklist?.items?.investigate_question) },
              { key: "telemetry", step: "2. EVIDENCE", desc: "Turn 4 Telemetry (101 pts)", icon: Activity, isDone: true },
              { key: "experiment", step: "3. EXPERIMENT", desc: "+10% Front Roll Stiffness", icon: Play, isDone: Boolean(workspace?.checklist?.items?.run_experiment) },
              { key: "vehicle", step: "4. COMPARE", desc: "Setup A vs B vs C", icon: Layers, isDone: Boolean(workspace?.checklist?.items?.compare_setups) },
              { key: "optimize", step: "5. OPTIMIZE", desc: "Pareto Frontier Sweep", icon: Sliders, isDone: Boolean(workspace?.checklist?.items?.run_optimization) },
              { key: "decision", step: "6. DECISION", desc: "Audit Provenance Hash", icon: Award, isDone: Boolean(workspace?.checklist?.items?.create_decision) },
            ].map((stage) => {
              const Icon = stage.icon;
              const isCurrent = activeTab === stage.key;
              return (
                <button
                  key={stage.key}
                  onClick={() => {
                    setActiveTab(stage.key as "question");
                    trackEvent(`nav_${stage.key}`);
                  }}
                  className={`flex cursor-pointer flex-col justify-between rounded border p-3 text-left transition-all ${
                    isCurrent
                      ? "border-signal bg-signal/15 text-white"
                      : stage.isDone
                        ? "border-signal/30 bg-signal/20 text-white hover:border-signal"
                        : "border-hairline bg-carbon text-zinc-400 hover:border-gray-600 hover:text-white"
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between">
                    <span className={`font-mono text-xs font-bold tracking-wider ${isCurrent ? "text-signal" : stage.isDone ? "text-signal" : "text-gray-400"}`}>
                      {stage.step}
                    </span>
                    <Icon size={13} className={isCurrent ? "text-signal" : stage.isDone ? "text-signal" : "text-zinc-400"} />
                  </div>
                  <div className="mt-0.5 text-xs leading-snug text-gray-400">{stage.desc}</div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Evaluation checklist (backend-derived) */}
        <div className="rounded border border-hairline bg-panel p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <CheckCircle2 size={16} className="text-signal" />
                <h3 className="text-xs font-bold uppercase tracking-wider text-white">Evaluation Checklist</h3>
              </div>
              <p className="mt-0.5 text-xs text-gray-400">
                Automatically verified against actual backend database state.
              </p>
            </div>
            <span className="rounded-full border border-signal/30 bg-carbon px-3 py-1 font-mono text-xs font-bold text-signal">
              {workspace?.checklist?.completed_count ?? 0} / 6 Completed
            </span>
          </div>

          <div className="grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-2 lg:grid-cols-3">
            {[
              { id: "investigate_question", label: "Investigate the prepared question", isDone: Boolean(workspace?.checklist?.items?.investigate_question), tab: "question" },
              { id: "run_experiment", label: "Run one experiment", isDone: Boolean(workspace?.checklist?.items?.run_experiment), tab: "experiment" },
              { id: "compare_setups", label: "Compare two setups", isDone: Boolean(workspace?.checklist?.items?.compare_setups), tab: "vehicle" },
              { id: "run_optimization", label: "Run optimization", isDone: Boolean(workspace?.checklist?.items?.run_optimization), tab: "optimize" },
              { id: "create_decision", label: "Create a decision", isDone: Boolean(workspace?.checklist?.items?.create_decision), tab: "decision" },
              { id: "try_own_question", label: "Try your own question", isDone: Boolean(workspace?.checklist?.items?.try_own_question), action: () => setShowCustomModal(true) },
            ].map((item) => (
              <div
                key={item.id}
                onClick={() => {
                  if (item.tab) setActiveTab(item.tab as "question");
                  if (item.action) item.action();
                }}
                className={`flex cursor-pointer items-center justify-between gap-3 rounded border p-3 transition-all ${
                  item.isDone
                    ? "border-signal/30 bg-signal/20 text-white"
                    : "border-hairline bg-carbon text-zinc-400 hover:border-gray-600 hover:text-white"
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <div
                    className={`flex h-4 w-4 items-center justify-center rounded text-xs font-bold ${
                      item.isDone ? "bg-signal text-black" : "border border-gray-600"
                    }`}
                  >
                    {item.isDone ? "✓" : ""}
                  </div>
                  <span className="text-xs font-medium">{item.label}</span>
                </div>
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-xs font-bold uppercase tracking-wider ${
                    item.isDone ? "bg-signal/20 text-signal" : "bg-gray-800 text-gray-400"
                  }`}
                >
                  {item.isDone ? "COMPLETED" : "PENDING"}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Full application studios (unrestricted normal app access) */}
        <div className="rounded border border-hairline bg-panel p-4">
          <div className="mb-3 flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2">
              <span className="rounded border border-signal/30 bg-signal/10 px-2 py-0.5 text-xs font-extrabold uppercase tracking-wider text-signal">
                FULL APPLICATION ACCESS
              </span>
              <span className="text-xs font-bold text-white">{studioScope.headline}</span>
            </div>
            <span className="font-mono text-xs text-zinc-400">{studioScope.meta}</span>
          </div>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
            {[
              { href: "/kinematics", name: "Kinematics", title: "3D Hardpoints", sub: "Double Wishbone CAE" },
              { href: "/handling", name: "Handling", title: "Yaw & Balance", sub: "Kus & Magic Formula" },
              { href: "/lap-sim", name: "Lap Sim", title: "Lap Simulation", sub: "Sectors & Velocity Map" },
              { href: "/correlation", name: "Telemetry", title: "Investigation", sub: "Sim vs Logged Overlays" },
              { href: "/quarter-car", name: "Quarter Car", title: "Dynamic Ride", sub: "2-DOF Solver & Freq" },
            ].map((s) => (
              <Link
                key={s.href}
                href={s.href}
                className="group rounded border border-hairline bg-carbon p-3.5 transition-all hover:border-signal/50"
              >
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-xs font-bold uppercase text-gray-400 group-hover:text-signal">{s.name}</span>
                  <ExternalLink size={12} className="text-zinc-400 group-hover:text-signal" />
                </div>
                <div className="text-xs font-bold text-white">{s.title}</div>
                <div className="mt-0.5 font-mono text-xs text-gray-400">{s.sub}</div>
              </Link>
            ))}
          </div>
        </div>

        {/* Value explainer */}
        <div className="rounded border border-signal/25 bg-panel p-5">
          <div className="flex items-start gap-3.5">
            <div className="mt-0.5 shrink-0 rounded border border-signal/30 bg-signal/15 p-2">
              <Sparkles size={18} className="text-signal" />
            </div>
            <div className="space-y-1 text-xs">
              <div className="font-mono text-xs font-bold uppercase tracking-wider text-signal">
                Connected Vehicle Dynamics Architecture
              </div>
              <p className="font-sans text-xs leading-relaxed text-zinc-200">
                Instead of manually moving setup values between simulation, telemetry and spreadsheets, SuspensionLab keeps the engineering question, evidence, experiment, comparison and decision connected.
              </p>
              <div className="flex flex-wrap items-center gap-2 pt-2 font-mono text-xs text-gray-400">
                <span className="rounded border border-hairline bg-carbon px-2 py-0.5 text-zinc-300">QUESTION</span>
                <span>-&gt;</span>
                <span className="rounded border border-hairline bg-carbon px-2 py-0.5 text-zinc-300">EVIDENCE</span>
                <span>-&gt;</span>
                <span className="rounded border border-hairline bg-carbon px-2 py-0.5 text-zinc-300">EXPERIMENT</span>
                <span>-&gt;</span>
                <span className="rounded border border-hairline bg-carbon px-2 py-0.5 text-zinc-300">COMPARE</span>
                <span>-&gt;</span>
                <span className="rounded border border-hairline bg-carbon px-2 py-0.5 text-zinc-300">OPTIMIZE</span>
                <span>-&gt;</span>
                <span className="rounded border border-signal/40 bg-carbon px-2 py-0.5 font-bold text-signal">DECISION</span>
              </div>
            </div>
          </div>
        </div>

        {/* Panels: the seven workflow stages, switched by the chips inside the card. */}
        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
          <section
            id="panel-evaluation.panel.question"
            data-testid="evaluation-panel-question"
            data-panel-state={visibility.shown.includes("evaluation.panel.question") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.question")}
          >
<div className="space-y-6">
          {/* Question Banner */}
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider border ${workspace?.engineering_question?.severity ? "bg-red-950/40 text-red-400 border-red-800/40" : "bg-carbon text-zinc-300 border-white/15"}`}>
                  {workspace?.engineering_question?.severity ?? "UNRATED"}
                </span>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider bg-carbon text-signal border border-signal">
                  EVALUATION DATASET
                </span>
                <span className="text-xs text-zinc-400 font-mono">
                  {workspace?.vehicle?.track_ref ? `Track: ${workspace.vehicle.track_ref}` : ""}
                </span>
              </div>
              <span className="text-xs text-gray-400 font-mono">
                {workspace?.engineering_question?.status ? `Status: ${workspace.engineering_question.status}` : ""}
              </span>
            </div>

            <h2 className="text-xl font-bold text-white leading-snug">
              {workspace?.engineering_question?.title}
            </h2>

            {workspace?.engineering_question?.question_text && (
              <p className="text-sm text-gray-300 leading-relaxed bg-[#0c0c0e] p-4 rounded-xl border border-[#1e1e22]">
                {workspace.engineering_question.question_text}
              </p>
            )}
          </div>

          {/* Prebuilt Investigation (4 Pillars) */}
          {investigation && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Pillar 1: WHAT IS HAPPENING */}
              <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-signal flex items-center gap-2">
                  <Info size={14} /> 1. WHAT IS HAPPENING?
                </div>
                <h4 className="font-bold text-white text-sm">{investigation.what_is_happening.summary}</h4>
                <p className="text-xs text-gray-400 leading-relaxed bg-[#0e0e11] p-3.5 rounded-xl border border-[#1e1e22]">
                  {investigation.what_is_happening.description}
                </p>
              </div>

              {/* Pillar 2: EVIDENCE */}
              <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-signal flex items-center gap-2">
                  <Activity size={14} /> 2. EVIDENCE (SYNTHETIC EVALUATION DATA)
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                  <div className="bg-[#0e0e11] p-3 rounded-xl border border-[#1e1e22]">
                    <div className="text-xs text-zinc-400 uppercase">Tire Load Spike (ΔFz)</div>
                    <div className="text-lg font-bold text-red-400 mt-0.5">
                      {investigation.evidence.peak_tire_load_variation_n} N
                    </div>
                  </div>
                  <div className="bg-[#0e0e11] p-3 rounded-xl border border-[#1e1e22]">
                    <div className="text-xs text-zinc-400 uppercase">Peak Damper Vel</div>
                    <div className="text-lg font-bold text-signal mt-0.5">
                      {investigation.evidence.max_damper_velocity_mms} mm/s
                    </div>
                  </div>
                  <div className="bg-[#0e0e11] p-3 rounded-xl border border-[#1e1e22]">
                    <div className="text-xs text-zinc-400 uppercase">Lat Accel Ramp Rate</div>
                    <div className="text-lg font-bold text-white mt-0.5">
                      {investigation.evidence.lateral_accel_rate_gs} G/s
                    </div>
                  </div>
                  <div className="bg-[#0e0e11] p-3 rounded-xl border border-[#1e1e22]">
                    <div className="text-xs text-zinc-400 uppercase">Settle Delay vs Target</div>
                    <div className="text-lg font-bold text-white mt-0.5">
                      {investigation.evidence.transient_settle_delay_s}s / {investigation.evidence.target_settle_s}s
                    </div>
                  </div>
                </div>
              </div>

              {/* Pillar 3: WHY? */}
              <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-signal flex items-center gap-2">
                  <Compass size={14} /> 3. WHY? (PHYSICAL ROOT CAUSE)
                </div>
                <h4 className="font-bold text-white text-sm">{investigation.why.root_cause}</h4>
                <p className="text-xs text-gray-400 leading-relaxed bg-[#0e0e11] p-3.5 rounded-xl border border-[#1e1e22]">
                  {investigation.why.explanation}
                </p>
              </div>

              {/* Pillar 4: WHAT SHOULD WE TEST? */}
              <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-signal flex items-center gap-2">
                  <Target size={14} /> 4. WHAT SHOULD WE TEST?
                </div>
                <ul className="space-y-2 text-xs text-gray-300">
                  {investigation.what_should_we_test.map((testItem, idx) => (
                    <li key={idx} className="bg-[#0e0e11] p-2.5 rounded-xl border border-[#1e1e22] flex items-start gap-2">
                      <span className="w-5 h-5 rounded-full bg-signal/20 text-signal flex items-center justify-center text-xs shrink-0 font-bold">
                        {idx + 1}
                      </span>
                      <span>{testItem}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <div className="pt-2 flex flex-wrap gap-3">
            <button
              onClick={() => setActiveTab("experiment")}
              className="px-5 py-2.5 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 flex items-center gap-2"
            >
              Step 2: Run Prepared Experiment (+10% ARB) <ArrowRight size={14} />
            </button>
            <button
              onClick={() => setActiveTab("vehicle")}
              className="px-5 py-2.5 bg-[#17171b] border border-[#26262a] text-xs font-bold rounded-xl hover:text-white flex items-center gap-2"
            >
              Step 3: Compare Setup A vs Setup B
            </button>
          </div>
        </div>
          </section>
          <section
            id="panel-evaluation.panel.vehicle"
            data-testid="evaluation-panel-vehicle"
            data-panel-state={visibility.shown.includes("evaluation.panel.vehicle") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.vehicle")}
          >
<div className="space-y-6">
          {/* Vehicle Specifications Card */}
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="px-2 py-0.5 rounded text-xs font-bold uppercase tracking-wider bg-signal/20 text-signal">
                  EVALUATION DATASET
                </span>
                <h3 className="text-lg font-bold text-white mt-1 flex items-center gap-2">
                  <Car size={18} className="text-signal" /> {workspace?.vehicle?.car_ref} — Formula Student EV Specifications
                </h3>
              </div>
              <span className="text-xs text-zinc-400 font-mono">
                Formula Student Electric (4WD In-Hub)
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-xs text-zinc-400 uppercase">Sprung Mass (Corner)</div>
                <div className="text-base font-bold text-white mt-0.5">50.0 kg</div>
              </div>
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-xs text-zinc-400 uppercase">Unsprung Mass</div>
                <div className="text-base font-bold text-white mt-0.5">10.5 kg</div>
              </div>
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-xs text-zinc-400 uppercase">Wheelbase</div>
                <div className="text-base font-bold text-white mt-0.5">1,530 mm</div>
              </div>
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-xs text-zinc-400 uppercase">Track Width (F/R)</div>
                <div className="text-base font-bold text-white mt-0.5">1200 / 1180 mm</div>
              </div>
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-xs text-zinc-400 uppercase">Weight Dist (F/R)</div>
                <div className="text-base font-bold text-white mt-0.5">46% / 54%</div>
              </div>
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-xs text-zinc-400 uppercase">Motion Ratio</div>
                <div className="text-base font-bold text-white mt-0.5">0.92</div>
              </div>
            </div>
          </div>

          {/* Setup Comparator Tool (Setup A vs Setup B vs Setup C) */}
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <Layers size={16} className="text-signal" /> Multi-Setup Comparative Analysis (Real Persisted Setups)
                </h3>
                <p className="text-xs text-gray-400 mt-0.5">
                  Side-by-side comparison of genuine physics simulation results across stored setup profiles.
                </p>
              </div>

              <div className="flex items-center gap-3 text-xs">
                <div>
                  <span className="text-gray-400 mr-2">Compare Setup 1:</span>
                  <select
                    value={selectedSetupA}
                    onChange={(e) => setSelectedSetupA(e.target.value)}
                    className="bg-[#17171b] border border-[#252528] rounded-lg px-2.5 py-1.5 text-white"
                  >
                    {setups.map((s) => (
                      <option key={s.id} value={s.name}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <span className="text-gray-400 mr-2">vs Setup 2:</span>
                  <select
                    value={selectedSetupB}
                    onChange={(e) => setSelectedSetupB(e.target.value)}
                    className="bg-[#17171b] border border-[#252528] rounded-lg px-2.5 py-1.5 text-white"
                  >
                    {setups.map((s) => (
                      <option key={s.id} value={s.name}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </div>

            {/* Comparison Matrix Table */}
            <div className="overflow-x-auto border border-[#252528] rounded-xl">
              <table className="w-full text-xs text-left">
                <thead className="bg-[#17171b] text-gray-400 font-mono text-xs uppercase border-b border-[#252528]">
                  <tr>
                    <th className="p-3">Parameter / KPI</th>
                    <th className="p-3 text-signal">{setupA?.name}</th>
                    <th className="p-3 text-signal">{setupB?.name}</th>
                    <th className="p-3">Physical Difference / Tradeoff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#222] font-mono">
                  <tr>
                    <td className="p-3 text-gray-300 font-sans">Front Spring Rate (k_s)</td>
                    <td className="p-3 text-white font-bold">{setupA?.params?.k_s} N/m</td>
                    <td className="p-3 text-white font-bold">{setupB?.params?.k_s} N/m</td>
                    <td className="p-3 text-gray-400">
                      {((setupB?.params?.k_s || 0) - (setupA?.params?.k_s || 0)) > 0 ? (
                        <span className="text-red-400">+{(setupB?.params?.k_s || 0) - (setupA?.params?.k_s || 0)} N/m (Stiffer heave)</span>
                      ) : (
                        <span>Same</span>
                      )}
                    </td>
                  </tr>
                  <tr>
                    <td className="p-3 text-gray-300 font-sans">Damper Damping (c)</td>
                    <td className="p-3 text-white font-bold">{setupA?.params?.c} Ns/m</td>
                    <td className="p-3 text-white font-bold">{setupB?.params?.c} Ns/m</td>
                    <td className="p-3 text-gray-400">
                      {((setupB?.params?.c || 0) - (setupA?.params?.c || 0)) > 0 ? (
                        <span className="text-red-400">+{(setupB?.params?.c || 0) - (setupA?.params?.c || 0)} Ns/m (Higher rebound force)</span>
                      ) : (
                        <span>Same</span>
                      )}
                    </td>
                  </tr>
                  <tr>
                    <td className="p-3 text-gray-300 font-sans">Front ARB Rate (k_arb_f)</td>
                    <td className="p-3 text-white font-bold">{setupA?.params?.k_arb_f} N/m</td>
                    <td className="p-3 text-white font-bold">{setupB?.params?.k_arb_f} N/m</td>
                    <td className="p-3 text-gray-400">
                      {((setupB?.params?.k_arb_f || 0) - (setupA?.params?.k_arb_f || 0)) > 0 ? (
                        <span className="text-signal">+44.4% front roll couple</span>
                      ) : (
                        <span>Baseline couple</span>
                      )}
                    </td>
                  </tr>
                  <tr>
                    <td className="p-3 text-gray-300 font-sans">Rear ARB Rate (k_arb_r)</td>
                    <td className="p-3 text-white font-bold">{setupA?.params?.k_arb_r} N/m</td>
                    <td className="p-3 text-white font-bold">{setupB?.params?.k_arb_r} N/m</td>
                    <td className="p-3 text-gray-400">
                      {((setupB?.params?.k_arb_r || 0) - (setupA?.params?.k_arb_r || 0)) < 0 ? (
                        <span className="text-signal">-42.1% rear roll stiffness (traction compliant)</span>
                      ) : (
                        <span>Balanced rear</span>
                      )}
                    </td>
                  </tr>
                  <tr className="bg-[#141418]">
                    <td className="p-3 text-white font-sans font-bold">Simulated RMS Body Accel</td>
                    <td className="p-3 text-signal font-bold">{setupA?.kpis?.rms_body_accel?.toFixed(3)} m/s²</td>
                    <td className="p-3 text-signal font-bold">{setupB?.kpis?.rms_body_accel?.toFixed(3)} m/s²</td>
                    <td className="p-3 text-gray-300">
                      Chassis heave disturbance delta:{" "}
                      {setupA?.kpis?.rms_body_accel && setupB?.kpis?.rms_body_accel ? (
                        <span className="font-bold">
                          {(((setupB.kpis.rms_body_accel - setupA.kpis.rms_body_accel) / setupA.kpis.rms_body_accel) * 100).toFixed(1)}%
                        </span>
                      ) : "—"}
                    </td>
                  </tr>
                  <tr className="bg-[#141418]">
                    <td className="p-3 text-white font-sans font-bold">Tire Load Variation (RMS)</td>
                    <td className="p-3 text-signal font-bold">{setupA?.kpis?.tire_load_variation_rms?.toFixed(1)} N</td>
                    <td className="p-3 text-signal font-bold">{setupB?.kpis?.tire_load_variation_rms?.toFixed(1)} N</td>
                    <td className="p-3 text-gray-300">
                      Grip consistency delta:{" "}
                      {setupA?.kpis?.tire_load_variation_rms && setupB?.kpis?.tire_load_variation_rms ? (
                        <span className={setupB.kpis.tire_load_variation_rms > setupA.kpis.tire_load_variation_rms ? "text-red-400 font-bold" : "text-signal font-bold"}>
                          {(((setupB.kpis.tire_load_variation_rms - setupA.kpis.tire_load_variation_rms) / setupA.kpis.tire_load_variation_rms) * 100).toFixed(1)}%
                        </span>
                      ) : "—"}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
          </section>
          <section
            id="panel-evaluation.panel.experiment"
            data-testid="evaluation-panel-experiment"
            data-panel-state={visibility.shown.includes("evaluation.panel.experiment") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.experiment")}
          >
<div className="space-y-6">
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <Sparkles size={16} className="text-signal" /> Hero Hypothesis Experiment
              </h3>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider bg-signal/40 text-signal border border-signal/40">
                PREPARED DEMONSTRATION
              </span>
            </div>

            <p className="text-xs text-gray-400">
              Prepared experiment: evaluate whether increasing front roll stiffness attenuates roll angle or exacerbates transient tire-load variation.
            </p>

            <div className="space-y-3">
              <div>
                <label className="text-xs text-gray-400 block mb-1">Physical Hypothesis</label>
                <input
                  type="text"
                  value={hypothesisText}
                  onChange={(e) => setHypothesisText(e.target.value)}
                  className="w-full bg-[#17171b] border border-[#252528] rounded-xl px-3.5 py-2.5 text-xs text-white"
                />
              </div>

              <div className="p-3 bg-[#0d0d10] border border-[#222] rounded-xl text-xs space-y-1">
                <div className="text-gray-400 font-bold">Planned Parameter Change:</div>
                <div className="font-mono text-signal">Front ARB (k_arb_f): 4,500 N/m → 4,950 N/m (+10.0%)</div>
              </div>
            </div>

            {expError && (
              <div className="p-3 bg-red-950/30 border border-red-500/30 text-red-400 text-xs rounded-xl">
                {expError}
              </div>
            )}

            <button
              onClick={handleRunExperiment}
              disabled={!trial || experimenting || isExpired || simsUsed >= simsLimit}
              className="py-3 px-6 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 transition-all disabled:border-white/15 disabled:bg-white/10 disabled:text-zinc-400 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {experimenting ? "Executing ODE Physics & Tradeoff Engine…" : "Run Prepared Experiment (Computes Real Tradeoffs)"}
            </button>
          </div>

          {/* Experiment Provenance Ledger */}
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <h4 className="text-sm font-bold text-white flex items-center gap-2">
              <FileText size={16} className="text-signal" /> Experiment Provenance Ledger
            </h4>

            {workspace?.experiment_history && workspace.experiment_history.length > 0 ? (
              <div className="space-y-4">
                {workspace.experiment_history.map((exp) => (
                  <div key={exp.id} className="bg-[#17171b] border border-[#252528] rounded-xl p-4 text-xs space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-signal">{exp.simulation_run_id}</span>
                      <span className="text-xs text-zinc-400">
                        {exp.created_at?.slice(0, 19).replace("T", " ")}
                      </span>
                    </div>
                    <p className="text-gray-300 font-medium">{exp.hypothesis}</p>

                    {/* Tradeoffs: Improvements vs Regressions */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                      {/* Improvements */}
                      <div className="bg-[#101912] p-3 rounded-lg border border-signal/20">
                        <div className="text-xs font-bold text-signal uppercase tracking-wider flex items-center gap-1 mb-1.5">
                          <TrendingUp size={12} /> What Improved ({exp.improvements?.length || 0})
                        </div>
                        {exp.improvements && exp.improvements.length > 0 ? (
                          <ul className="space-y-1 text-gray-300 text-xs">
                            {exp.improvements.map((imp, i) => (
                              <li key={i} className="flex justify-between">
                                <span>{imp.label}</span>
                                <span className="text-signal font-mono font-bold">
                                  {imp.delta_pct > 0 ? `+${imp.delta_pct.toFixed(1)}%` : `${imp.delta_pct.toFixed(1)}%`}
                                </span>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <div className="text-zinc-400 text-xs">No significant improvements recorded</div>
                        )}
                      </div>

                      {/* Regressions */}
                      <div className="bg-[#1c1214] p-3 rounded-lg border border-red-500/20">
                        <div className="text-xs font-bold text-red-400 uppercase tracking-wider flex items-center gap-1 mb-1.5">
                          <TrendingDown size={12} /> What Got Worse ({exp.regressions?.length || 0})
                        </div>
                        {exp.regressions && exp.regressions.length > 0 ? (
                          <ul className="space-y-1 text-gray-300 text-xs">
                            {exp.regressions.map((reg, i) => (
                              <li key={i} className="flex justify-between">
                                <span>{reg.label}</span>
                                <span className="text-red-400 font-mono font-bold">
                                  {reg.delta_pct > 0 ? `+${reg.delta_pct.toFixed(1)}%` : `${reg.delta_pct.toFixed(1)}%`}
                                </span>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <div className="text-zinc-400 text-xs">Zero physical tradeoffs observed</div>
                        )}
                      </div>
                    </div>

                    <div className="pt-1 text-xs text-zinc-400 font-mono truncate">
                      Reproducibility SHA-256: {exp.reproducibility_hash}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-zinc-400 py-4 text-center">No experiment history available yet.</p>
            )}

            <div className="pt-3 flex flex-wrap gap-3 border-t border-[#222]">
              <button
                onClick={() => setActiveTab("vehicle")}
                className="px-5 py-2.5 bg-[#17171b] border border-[#26262a] text-xs font-bold rounded-xl hover:text-white flex items-center gap-2 cursor-pointer"
              >
                Next Step: Compare Setups A vs B <ArrowRight size={14} />
              </button>
              <button
                onClick={() => setActiveTab("optimize")}
                className="px-5 py-2.5 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 flex items-center gap-2 cursor-pointer"
              >
                Next Step: Solve Pareto Optimization <ArrowRight size={14} />
              </button>
            </div>
          </div>
        </div>
          </section>
          <section
            id="panel-evaluation.panel.optimize"
            data-testid="evaluation-panel-optimize"
            data-panel-state={visibility.shown.includes("evaluation.panel.optimize") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.optimize")}
          >
<div className="space-y-6">
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <Target size={16} className="text-signal" /> Multi-Objective Pareto Frontier Optimizer
              </h3>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider bg-signal/15 text-signal border border-signal/30">
                PREPARED DEMONSTRATION
              </span>
            </div>

            <p className="text-xs text-gray-400">
              Sweeps candidate spring and damping ranges on the Formula Student EV platform to discover the non-dominated Pareto frontier between ride acceleration (comfort/heave) and tire load variation (grip consistency).
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs font-mono">
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-gray-400 text-xs uppercase font-bold">Objective 1</div>
                <div className="text-white font-bold mt-1">Minimize RMS Body Acceleration (m/s²)</div>
              </div>
              <div className="bg-[#17171b] p-3 rounded-xl border border-[#252528]">
                <div className="text-gray-400 text-xs uppercase font-bold">Objective 2</div>
                <div className="text-white font-bold mt-1">Minimize Peak Tire Load Variation (N)</div>
              </div>
            </div>

            <button
              onClick={handleRunParetoOptimization}
              disabled={!trial || optimizing || isExpired || simsUsed >= simsLimit}
              className="py-3 px-6 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 transition-all disabled:border-white/15 disabled:bg-white/10 disabled:text-zinc-400 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {optimizing ? "Sweeping Candidate Setups via SciPy ODE..." : "Execute Pareto Optimizer (Live Grid Search)"}
            </button>
          </div>

          {paretoData && (
            <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-6">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold text-white flex items-center gap-2">
                  <Award size={16} className="text-signal" /> Pareto Frontier (Non-Dominated Optimal Setups)
                </h4>
                <span className="text-xs text-gray-400 font-mono">
                  {paretoData.pareto_result?.frontier?.length || 0} non-dominated points discovered
                </span>
              </div>

              {/* Best Compromise Banner */}
              {paretoData.pareto_result?.best_compromise && (
                <div className="bg-[#101912] p-4 rounded-xl border border-signal/30 flex items-center justify-between">
                  <div>
                    <div className="text-xs font-bold text-signal uppercase tracking-wider">
                      Recommended Best Compromise Point
                    </div>
                    <div className="text-xs font-mono text-white mt-1">
                      k_s: {paretoData.pareto_result.best_compromise.params?.k_s} N/m | c: {paretoData.pareto_result.best_compromise.params?.c} Ns/m
                    </div>
                  </div>
                  <button
                    onClick={() => {
                      setParams(paretoData.pareto_result.best_compromise.params);
                      setActiveTab("simulate");
                    }}
                    className="px-3 py-1.5 bg-signal text-black text-xs font-bold rounded-lg hover:brightness-110"
                  >
                    Load into Solver
                  </button>
                </div>
              )}

              {/* Frontier Points Table */}
              <div className="overflow-x-auto border border-[#252528] rounded-xl">
                <table className="w-full text-xs text-left font-mono">
                  <thead className="bg-[#17171b] text-gray-400 text-xs uppercase border-b border-[#252528]">
                    <tr>
                      <th className="p-3">Rank</th>
                      <th className="p-3">Spring k_s (N/m)</th>
                      <th className="p-3">Damper c (Ns/m)</th>
                      <th className="p-3 text-signal">RMS Accel (m/s²)</th>
                      <th className="p-3 text-signal">Tire Load Var (N)</th>
                      <th className="p-3">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#222]">
                    {(paretoData.pareto_result?.frontier || []).map((pt: any, idx: number) => (
                      <tr key={idx} className="hover:bg-white/5">
                        <td className="p-3 font-bold text-signal">Rank 0 (Optimal)</td>
                        <td className="p-3 text-white">{pt.params?.k_s}</td>
                        <td className="p-3 text-white">{pt.params?.c}</td>
                        <td className="p-3 text-signal font-bold">{pt.objectives?.rms_body_accel?.toFixed(3)}</td>
                        <td className="p-3 text-signal font-bold">{pt.objectives?.tire_load_variation?.toFixed(1)}</td>
                        <td className="p-3">
                          <button
                            onClick={() => {
                              setParams(pt.params);
                              setActiveTab("simulate");
                            }}
                            className="text-xs text-signal hover:underline"
                          >
                            Simulate
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="pt-3 flex justify-end border-t border-[#222]">
                <button
                  onClick={() => setActiveTab("decision")}
                  className="px-5 py-2.5 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 flex items-center gap-2 cursor-pointer"
                >
                  Next Step: Create Engineering Decision <ArrowRight size={14} />
                </button>
              </div>
            </div>
          )}
        </div>
          </section>
          <section
            id="panel-evaluation.panel.decision"
            data-testid="evaluation-panel-decision"
            data-panel-state={visibility.shown.includes("evaluation.panel.decision") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.decision")}
          >
<div className="space-y-6">
          <div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <Award size={16} className="text-signal" /> Formal Engineering Decision Workflow Demo
              </h3>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider bg-signal/40 text-signal border border-signal/40">
                DECISION WORKFLOW DEMO
              </span>
            </div>

            <p className="text-xs text-gray-400 leading-relaxed">
              In SuspensionLab PRO, engineering decisions are not fabricated strings. They are audit-defensible, cryptographic records linking simulations, telemetry evidence, candidate options, and mandatory tradeoffs.
            </p>

            <div className="p-4 bg-[#0e0e11] border border-[#222] rounded-xl space-y-3 text-xs">
              <div className="font-bold text-white">Target Engineering Question:</div>
              {workspace?.engineering_question?.title ? (
                <div className="text-gray-300 font-medium">&quot;{workspace.engineering_question.title}&quot;</div>
              ) : (
                <input
                  type="text"
                  value={decQuestionTitle}
                  onChange={(e) => setDecQuestionTitle(e.target.value)}
                  placeholder="Enter the question this decision answers (required)"
                  className="mt-1 w-full rounded-lg border border-[#252528] bg-[#17171b] px-3 py-2 font-mono text-white placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none"
                />
              )}
              <p className="text-xs text-zinc-400">The record stores only what you enter below. Nothing is pre-filled.</p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                <label className="block">
                  <span className="text-xs text-zinc-400 uppercase font-bold">Selected setup name *</span>
                  <input
                    type="text"
                    value={decSetupName}
                    onChange={(e) => setDecSetupName(e.target.value)}
                    placeholder="e.g. Setup B - High Roll Stiffness"
                    className="mt-1 w-full rounded-lg border border-[#252528] bg-[#17171b] px-3 py-2 font-mono text-white placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none"
                  />
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {([
                    ["k_s", "Spring k_s (N/m)", decKs, setDecKs],
                    ["c", "Damper c (Ns/m)", decC, setDecC],
                    ["k_arb_f", "ARB front (N/m at wheel)", decArbF, setDecArbF],
                    ["k_arb_r", "ARB rear (N/m at wheel)", decArbR, setDecArbR],
                  ] as const).map(([key, label, val, setter]) => (
                    <label className="block" key={key}>
                      <span className="text-xs text-zinc-400 uppercase font-bold">{label}</span>
                      <input
                        type="number"
                        value={val}
                        onChange={(e) => setter(e.target.value)}
                        placeholder="0"
                        className="mt-1 w-full rounded-lg border border-[#252528] bg-[#17171b] px-2.5 py-2 font-mono text-white placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none"
                      />
                    </label>
                  ))}
                </div>
              </div>

              <label className="block">
                <span className="text-xs text-zinc-400 uppercase font-bold">Engineering justification *</span>
                <textarea
                  value={decReason}
                  onChange={(e) => setDecReason(e.target.value)}
                  rows={3}
                  placeholder="Why this option, in your own words, referencing the evidence you actually ran."
                  className="mt-1 w-full rounded-lg border border-[#252528] bg-[#17171b] px-3 py-2 text-gray-200 placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none"
                />
              </label>

              <div className="space-y-2">
                <div className="text-xs text-zinc-400 uppercase font-bold">Tradeoffs *</div>
                {decTradeoffs.map((t, i) => (
                  <div className="grid grid-cols-1 sm:grid-cols-[1fr_110px_170px] gap-2" key={i}>
                    <input
                      type="text"
                      value={t.parameter}
                      onChange={(e) => setDecTradeoffs(decTradeoffs.map((x, j) => (j === i ? { ...x, parameter: e.target.value } : x)))}
                      placeholder="parameter, e.g. tire_load_variation"
                      className="rounded-lg border border-[#252528] bg-[#17171b] px-2.5 py-2 font-mono text-white placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none"
                    />
                    <input
                      type="number"
                      value={t.delta_pct}
                      onChange={(e) => setDecTradeoffs(decTradeoffs.map((x, j) => (j === i ? { ...x, delta_pct: e.target.value } : x)))}
                      placeholder="delta %"
                      className="rounded-lg border border-[#252528] bg-[#17171b] px-2.5 py-2 font-mono text-white placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none"
                    />
                    <select
                      value={t.status}
                      onChange={(e) => setDecTradeoffs(decTradeoffs.map((x, j) => (j === i ? { ...x, status: e.target.value } : x)))}
                      className="rounded-lg border border-[#252528] bg-[#17171b] px-2.5 py-2 font-mono text-white focus:border-signal/60 focus:outline-none"
                    >
                      <option value="IMPROVEMENT">IMPROVEMENT</option>
                      <option value="ACCEPTABLE_REGRESSION">ACCEPTABLE_REGRESSION</option>
                      <option value="REGRESSION">REGRESSION</option>
                    </select>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => setDecTradeoffs([...decTradeoffs, { parameter: "", delta_pct: "", status: "IMPROVEMENT" }])}
                  className="rounded-lg border border-hairline bg-carbon px-2.5 py-1.5 text-xs text-zinc-300 hover:border-signal hover:text-signal"
                >
                  + Add tradeoff
                </button>
              </div>

              {decisionFormError && (
                <div role="alert" className="rounded-lg border border-white/15 bg-panel px-3 py-2 text-xs text-zinc-200 flex items-center gap-2">
                  <AlertTriangle size={12} className="shrink-0 text-zinc-400" />
                  {decisionFormError}
                </div>
              )}
            </div>

            <button
              onClick={handleCreateDecision}
              disabled={creatingDecision || isExpired || !decSetupName.trim() || !decReason.trim() || (!workspace?.engineering_question?.title && !decQuestionTitle.trim())}
              className="py-3 px-6 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 transition-all disabled:border-white/15 disabled:bg-white/10 disabled:text-zinc-400 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {creatingDecision ? "Preparing demonstration…" : "Create Demonstration Decision"}
            </button>
          </div>

          {decisionRecord && (
            <div className="bg-panel border-2 border-signal/50 rounded-2xl p-6 shadow-2xl space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <CheckCircle2 size={20} className="text-signal" />
                  <span className="text-sm font-bold text-white">
                    Demonstration decision created, exactly as you entered it
                  </span>
                </div>
                <span className="px-2.5 py-0.5 rounded text-xs font-bold uppercase tracking-wider bg-carbon text-zinc-300 border border-white/15">
                  Not saved
                </span>
              </div>

              <div className="text-xs space-y-2">
                <div>
                  <span className="text-gray-400 font-bold">Justification: </span>
                  <span className="text-gray-200">{decisionRecord.reason}</span>
                </div>
                <div className="text-xs font-mono text-gray-400 bg-black/40 p-3 rounded-xl border border-white/5 break-all">
                  SHA-256 Provenance Hash (demonstration, not stored): {decisionRecord.provenance_hash}
                </div>
              </div>

              <div className="pt-3 flex justify-end border-t border-[#222]">
                <button
                  onClick={() => {
                    const el = document.getElementById("feedback-section");
                    if (el) el.scrollIntoView({ behavior: "smooth" });
                  }}
                  className="px-5 py-2.5 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 flex items-center gap-2 cursor-pointer"
                >
                  Next Step: Submit Evaluation Feedback <ArrowRight size={14} />
                </button>
              </div>
            </div>
          )}
        </div>
          </section>
          <section
            id="panel-evaluation.panel.telemetry"
            data-testid="evaluation-panel-telemetry"
            data-panel-state={visibility.shown.includes("evaluation.panel.telemetry") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.telemetry")}
          >
<div className="bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded text-xs font-bold uppercase tracking-wider bg-signal/10 text-signal border border-signal/40">
                  SYNTHETIC EVALUATION DATA
                </span>
                <span className="text-xs text-gray-400 font-mono">
                  Session: {workspace?.telemetry_session?.name}
                </span>
              </div>
              <h3 className="text-lg font-bold text-white mt-1 flex items-center gap-2">
                <Activity size={18} className="text-signal" /> Turn 4 Corner Entry Transient Telemetry
              </h3>
            </div>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider bg-signal/40 text-signal border border-signal/40">
              100% REPRODUCIBLE
            </span>
          </div>

          {/* Time Scrubber */}
          <div className="space-y-2 bg-[#17171b] p-4 rounded-xl border border-[#252528]">
            <div className="flex items-center justify-between text-xs font-mono">
              <span className="text-gray-400">Scrub Time Slice: t = {currentTelemPoint?.time.toFixed(2)}s / 5.00s</span>
              <span className="text-signal font-bold">
                {currentTelemPoint?.time >= 1.5 && currentTelemPoint?.time <= 2.2
                  ? "⚠️ Corner Entry Transient Spike"
                  : "Normal Operating State"}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={Math.max(0, telemData.length - 1)}
              value={telemetryIndex}
              onChange={(e) => setTelemetryIndex(parseInt(e.target.value))}
              className="w-full accent-signal"
            />
          </div>

          {/* Synchronized Channel Gauges */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs font-mono">
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Vehicle Speed</div>
              <div className="text-xl font-bold text-white mt-1">
                {currentTelemPoint?.vehicle_speed_kmh} km/h
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Lateral Accel</div>
              <div className="text-xl font-bold text-signal mt-1">
                {currentTelemPoint?.lateral_accel_g} G
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Steering Angle</div>
              <div className="text-xl font-bold text-white mt-1">
                {currentTelemPoint?.steering_angle_deg}°
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Outer Tire Normal Load</div>
              <div className="text-xl font-bold text-red-400 mt-1">
                {currentTelemPoint?.tire_load_fl_n} N
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">FL Susp Travel</div>
              <div className="text-xl font-bold text-white mt-1">
                {currentTelemPoint?.susp_travel_fl_mm} mm
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Damper Velocity</div>
              <div className="text-xl font-bold text-signal mt-1">
                {currentTelemPoint?.damper_velocity_fl_mms} mm/s
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Wheel Speed (FL)</div>
              <div className="text-xl font-bold text-white mt-1">
                {currentTelemPoint?.wheel_speed_fl_rpm} RPM
              </div>
            </div>
            <div className="bg-[#17171b] p-4 rounded-xl border border-[#252528]">
              <div className="text-xs text-zinc-400 uppercase">Yaw Rate</div>
              <div className="text-xl font-bold text-white mt-1">
                {currentTelemPoint?.yaw_rate_degs} °/s
              </div>
            </div>
          </div>
        </div>
          </section>
          <section
            id="panel-evaluation.panel.simulate"
            data-testid="evaluation-panel-simulate"
            data-panel-state={visibility.shown.includes("evaluation.panel.simulate") ? "shown" : "hidden"}
            className={panelClassName(visibility, "evaluation.panel.simulate")}
          >
<div className="space-y-6">
          {/* KPI Output Table */}
          <div className="lg:col-span-2 bg-[#111114] border border-[#222] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <Gauge size={16} className="text-signal" /> Solver Physical KPIs
              </h3>
              <span className="text-xs font-mono text-zinc-400">
                Calculated by scipy.integrate.solve_ivp
              </span>
            </div>

            {simResult ? (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2">
                {Object.entries(simResult).map(([kpiKey, val]) => (
                  <div key={kpiKey} className="bg-[#17171b] p-3.5 rounded-xl border border-[#252528]">
                    <div className="text-xs text-gray-400 uppercase font-bold truncate">
                      {kpiKey.replace(/_/g, " ")}
                    </div>
                    <div className="text-lg font-mono font-bold text-white mt-1">
                      {typeof val === "number" ? val.toFixed(3) : val}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-12 text-center text-zinc-400 text-xs">
                No simulation results yet. Click &apos;Run Simulation&apos; to execute.
              </div>
            )}
          </div>
        </div>
          </section>
          </div>
          <PanelChips
            panels={EVALUATION_PANELS}
            activeId={activePanel}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </div>

        {/* Customer feedback (customer discovery) */}
        <div id="feedback-section" className="space-y-4 rounded border border-hairline bg-panel p-6">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h3 className="flex items-center gap-2 text-base font-bold text-white">
                <MessageSquare size={18} className="text-signal" /> Evaluation Feedback & Customer Discovery
              </h3>
              <p className="mt-0.5 text-xs text-gray-400">
                Help us tailor SuspensionLab PRO. Responses are saved directly to your evaluation organization.
              </p>
            </div>
            {feedbackSuccess && (
              <span className="flex items-center gap-1.5 self-start rounded-full border border-signal/40 bg-signal/20 px-3 py-1 text-xs font-semibold text-signal sm:self-auto">
                <Check size={14} /> Feedback saved to organization
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 text-xs md:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-gray-300">
                What was the most valuable part?
              </label>
              <textarea
                rows={3}
                value={feedbackValuable}
                onChange={(e) => setFeedbackValuable(e.target.value)}
                placeholder="e.g. Real-time Pareto frontier linking the Turn 4 telemetry spike directly to setup tradeoffs..."
                className="w-full rounded border border-hairline bg-carbon p-3 text-xs text-white outline-none placeholder:text-zinc-300 focus:border-signal/60"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-gray-300">
                What prevented you from using this more?
              </label>
              <textarea
                rows={3}
                value={feedbackPrevented}
                onChange={(e) => setFeedbackPrevented(e.target.value)}
                placeholder="e.g. Would like custom CSV telemetry upload or multi-body suspension CAD kinematic geometry import..."
                className="w-full rounded border border-hairline bg-carbon p-3 text-xs text-white outline-none placeholder:text-zinc-300 focus:border-signal/60"
              />
            </div>
          </div>

          <div className="flex justify-end pt-1">
            <button
              onClick={handleSubmitFeedback}
              disabled={submittingFeedback || (!feedbackValuable.trim() && !feedbackPrevented.trim())}
              className="flex cursor-pointer items-center gap-2 rounded border border-signal bg-signal px-6 py-2.5 text-xs font-bold text-carbon hover:bg-[#d6f56e] disabled:border-white/15 disabled:bg-white/10 disabled:text-zinc-400 disabled:cursor-not-allowed"
            >
              {submittingFeedback ? "Saving Feedback..." : "Submit Engineering Feedback"} <ArrowRight size={14} />
            </button>
          </div>
        </div>

      {/* ── Custom Question Modal ("TRY YOUR OWN ENGINEERING QUESTION") ── */}
      {showCustomModal && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#111114] border border-[#26262a] rounded-2xl p-6 max-w-lg w-full space-y-4 shadow-2xl animate-in zoom-in-95 duration-150">
            <div className="flex items-center justify-between border-b border-[#222] pb-3">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <PlusCircle size={16} className="text-signal" /> Formulate Custom Engineering Question
              </h3>
              <button
                onClick={() => setShowCustomModal(false)}
                className="text-gray-400 hover:text-white"
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleCreateCustomQuestion} className="space-y-4 text-xs">
              <div>
                <label className="block text-gray-400 mb-1">Question Title</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Does reducing rear roll stiffness improve throttle traction?"
                  value={customQuestionTitle}
                  onChange={(e) => setCustomQuestionTitle(e.target.value)}
                  className="w-full bg-[#17171b] border border-[#26262a] rounded-xl px-3 py-2 text-white text-xs"
                />
              </div>

              <div>
                <label className="block text-gray-400 mb-1">Physical Context & Hypothesis</label>
                <textarea
                  rows={3}
                  placeholder="Describe vehicle operating conditions, track corners, and targeted tradeoffs..."
                  value={customQuestionText}
                  onChange={(e) => setCustomQuestionText(e.target.value)}
                  className="w-full bg-[#17171b] border border-[#26262a] rounded-xl p-3 text-white text-xs"
                />
              </div>

              <div>
                <label className="block text-gray-400 mb-1">Severity (optional)</label>
                <select
                  value={customQuestionSeverity}
                  onChange={(e) => setCustomQuestionSeverity(e.target.value)}
                  className="w-full bg-[#17171b] border border-[#26262a] rounded-xl px-3 py-2 text-white text-xs"
                >
                  <option value="">Unrated</option>
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="WARNING">WARNING</option>
                  <option value="INFO">INFO</option>
                </select>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCustomModal(false)}
                  className="px-4 py-2 bg-transparent text-gray-400 hover:text-white text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingCustomQ}
                  className="px-4 py-2 bg-signal text-carbon font-bold text-xs rounded-xl hover:brightness-110"
                >
                  {submittingCustomQ ? "Creating Question…" : "Create Question"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      </div>
    </StudioCockpit>
  );
}
