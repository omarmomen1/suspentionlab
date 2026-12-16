"use client";

import React, { useState, useEffect, useMemo } from "react";
import { buildDecisionChain } from "../lib/decisionChain";
import { heldRun } from "../lib/heldRun";
import Link from "next/link";
import { gateValidatedTier } from "../lib/v2/status";
import { backendStateCopy } from "../lib/serviceStatus";
import {
  Car,
  Wrench,
  Activity,
  Flag,
  Disc,
  Layers,
  Sparkles,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  TrendingDown,
  TrendingUp,
  Cpu,
  ArrowRight,
  RefreshCw,
  Compass,
  FileText,
  Clock,
  ExternalLink,
  Sliders,
  Maximize2,
  Plus,
} from "lucide-react";
import { useWorkspace } from "../contexts/WorkspaceContext";
import type { SimulationWorkspaceState } from "../contexts/WorkspaceContext";
import {
  EvidenceBadge,
  ValidationBadge,
  ConfidenceIndicator,
  WhyButton,
  EngineeringMetric,
  EngineeringCard,
  EngineeringQuestion,
  EvidenceGraph,
  EngineeringStatus,
  ExperimentButton,
  DecisionCard,
  ApprovalState,
  TelemetryChart,
  SimulationStatus,
  ConstraintWarning,
} from "./engineering";
import type { EngineeringQuestionData } from "./engineering/EngineeringQuestion";
import {
  VehicleHealthApi,
  VehicleHealthSummary,
  DigitalTwinApi,
  SetupProposalResponse,
  ReportsApi,
  SimulationApi,
  QuestionsApi,
  CommandCenterKpiResponse,
  EngineeringQuestionRecord,
} from "../lib/api_client";

export default function CommandCenterWorkspace() {
  const {
    mode,
    vehicle,
    setup,
    track,
    tire,
    simulation,
    validation,
    modelVersion,
    telemetry,
    optimization,
    activeVehicleContext,
    // A remembered run id is not a run: the context checks it against the registry and hands back
    // only what the registry returned. Everything on this page that names a run reads this.
    confirmedRunId,
    runCheck,
  } = useWorkspace();

  // Live Vehicle Health Matrix state (from actual backend)
  const [healthData, setHealthData] = useState<VehicleHealthSummary | null>(null);

  // A VALIDATED state is only shown when measured data backs it. The one measured figure this page
  // can see is a telemetry correlation percentage, and the app's own rule for calling a model
  // validated is a correlation of 85% or better. Without that, gateValidatedTier() downgrades a
  // VALIDATED state to PROVISIONAL, so no badge here can claim validation the app has not done.
  const measuredBacked = (healthData?.validation_health?.correlation_pct ?? 0) >= 85;
  const gateState = (state: unknown) => gateValidatedTier(state, measuredBacked) ?? "UNVALIDATED";
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  // Real KPI response state from backend
  const [kpiData, setKpiData] = useState<CommandCenterKpiResponse | null>(null);

  // A badge is a claim, so each card's badge is computed from the same data its contents read rather
  // than typed in. A cold load has no stream and no telemetry session, and both cards say so.
  const streamMeasured = healthData?.telemetry_freshness?.status === "STREAMING";
  const telemetryLoaded = activeVehicleContext.telemetrySession !== "No telemetry session";
  const vehicleLoaded = activeVehicleContext.vehicle !== "No vehicle selected";
  const runLoaded = Boolean(confirmedRunId);
  // The progression chain is built by a pure function so the gating rule can be asserted: a stage
  // reports its tier only once the workspace has reached it, and runLoaded is the workspace's own
  // activeRunId - a run the reader merely viewed never advances this chain.
  const chainStages = buildDecisionChain({
    telemetryLoaded,
    vehicleLoaded,
    runLoaded,
    optimizationId: optimization?.optimizationId,
    measuredBacked,
    approvedDecision: kpiData?.active_decision?.status === "APPROVED",
    validationTier: gateValidatedTier("VALIDATED", measuredBacked) ?? "UNVALIDATED",
  });
  const [kpisLoading, setKpisLoading] = useState(true);

  // Active engineering questions from backend
  const [questions, setQuestions] = useState<EngineeringQuestionRecord[]>([]);
  const [questionsLoading, setQuestionsLoading] = useState(true);

  // Active proposals & decisions
  const [proposals, setProposals] = useState<SetupProposalResponse[]>([]);
  const [proposalsLoading, setProposalsLoading] = useState(true);

  // Recent simulation runs. `runsLoading` is separate from an empty list on purpose: a card that
  // says "nothing recorded" before the registry has answered is asserting an absence it has not
  // checked, which is the same defect as asserting a run that is not there.
  const [recentRuns, setRecentRuns] = useState<any[]>([]);
  const [runsLoading, setRunsLoading] = useState(true);
  // "The registry answered with no runs" and "the registry did not answer" are different facts, and
  // a card that prints the first when the second happened is asserting an absence it never checked.
  const [runsError, setRunsError] = useState<string | null>(null);

  // Telemetry overlay toggle
  const [activeTelemetryTab, setActiveTelemetryTab] = useState<"trace" | "quadrants">("trace");

  // Ingest Question Modal State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newText, setNewText] = useState("");
  const [newSeverity, setNewSeverity] = useState<"CRITICAL" | "WARNING" | "INFO">("CRITICAL");
  const [newSubsystem, setNewSubsystem] = useState("Rear Damper & Aero Platform");
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Fetch real backend health, KPIs, questions, proposals, and runs
  const refreshBackendData = async () => {
    setHealthLoading(true);
    setKpisLoading(true);
    setQuestionsLoading(true);
    setHealthError(null);
    setRunsError(null);

    try {
      const [hRes, kpiRes, qRes, propRes, runsRes] = await Promise.all([
        VehicleHealthApi.assessAggregateHealth({
          modelParams: {
            m_s: vehicle.mass_kg ? vehicle.mass_kg / 4 : 200,
            k_s: setup.k_spring_rear || 38000,
            c: setup.c_damper_rear || 2800,
          },
          telemetryCorrelation: validation.correlation_pct ? validation.correlation_pct / 100 : undefined,
          activeRunLabel: confirmedRunId || undefined,
        }).catch(() => null),
        QuestionsApi.getCommandCenterKpis(activeVehicleContext.vehicle, activeVehicleContext.setup).catch((err) => {
          console.warn("Could not load command center KPIs:", err);
          return null;
        }),
        QuestionsApi.listQuestions().catch((err) => {
          console.warn("Could not list engineering questions:", err);
          return { questions: [], total: 0 };
        }),
        DigitalTwinApi.listProposals("active").catch(() => ({ proposals: [] })),
        ReportsApi.listRuns(5).catch((err: unknown) => {
          setRunsError(err instanceof Error ? err.message : "Run registry unavailable");
          return { total: 0, runs: [] };
        }),
      ]);

      if (hRes) setHealthData(hRes);
      setKpiData(kpiRes);
      setQuestions(qRes?.questions || []);
      setProposals(propRes?.proposals || []);
      setRecentRuns(runsRes?.runs || []);

      // Three different facts, three different sentences. A cold landing-page
      // load used to read "Engineering services unavailable" when the free
      // instance was only asleep after idle, and the same sentence appeared when
      // a 402 meant the account had no solve runs left. The summary now carries
      // which of them happened; the generic sentence is left for the case it
      // describes.
      if (hRes?.failure) {
        setHealthError(backendStateCopy(hRes.failure.state));
      } else if (!kpiRes && !hRes) {
        setHealthError(backendStateCopy("unavailable"));
      }
    } catch (err: any) {
      setHealthError(err?.message || "Failed connecting to engineering services");
      setKpiData(null);
    } finally {
      setHealthLoading(false);
      setKpisLoading(false);
      setQuestionsLoading(false);
      setProposalsLoading(false);
      setRunsLoading(false);
    }
  };

  useEffect(() => {
    // Wait for the registry to say whether the remembered run exists before asking the backend to
    // assess health for it: otherwise the health matrix is computed against a run id that may be
    // gone, and its Solver Status tile prints that id back onto the page.
    if (runCheck === "checking") return;
    refreshBackendData();
  }, [vehicle.id, setup.id, confirmedRunId, runCheck]);

  const handleCreateQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsCreating(true);
    setCreateError(null);
    try {
      const q = await QuestionsApi.createQuestion({
        title: newTitle,
        question_text: newText,
        severity: newSeverity,
        vehicle_id: activeVehicleContext.vehicle,
        setup_id: activeVehicleContext.setup,
        source: "ENGINEER_INPUT",
        context: {
          subsystem: newSubsystem || "Vehicle Dynamics",
          recommended_action: "Perform parametric sweep in ODE solver.",
        },
      });
      setIsCreateModalOpen(false);
      setNewTitle("");
      setNewText("");
      // Navigate to investigation room for this real question
      window.location.href = `/investigate?id=${encodeURIComponent(q.question_id)}`;
    } catch (err: any) {
      setCreateError(err?.message || "Failed creating question");
    } finally {
      setIsCreating(false);
    }
  };

  // The run this page is holding: the workspace's own run when the registry lists it, otherwise the
  // newest artifact the page received. Null means the page has nothing to show, and the cards say so.
  const held = heldRun(confirmedRunId, recentRuns);

  // The six tiles below read these and nothing else. A tile with no payload field for its number
  // says "not reported"; it does not fall back to a plausible value, a zero, or a state word that
  // reads like an answer.
  const mc = healthData?.model_confidence ?? null;
  const tf = healthData?.telemetry_freshness ?? null;
  const sh = healthData?.simulation_health ?? null;
  const vh = healthData?.validation_health ?? null;
  const dt = healthData?.digital_twin_health ?? null;
  const oe = healthData?.operating_envelope ?? null;
  const notReported = <span className="text-xs font-mono text-gray-500">not reported</span>;

  // Counters a payload did send, so a provenance popover can show what it read instead of a
  // confidence nobody computed.
  const counters = (entries: Record<string, number | null | undefined>): Record<string, number> | undefined => {
    const kept = Object.entries(entries).filter(([, v]) => typeof v === "number" && Number.isFinite(v));
    return kept.length > 0 ? Object.fromEntries(kept as [string, number][]) : undefined;
  };
  // The solve state this card may print. `simulation.status` belongs to `confirmedRunId` - both are
  // written by the same event - so it may describe a run the workspace ran. For an artifact the
  // workspace did not run, this page knows nothing about the solve and says UNKNOWN.
  const solverState: SimulationWorkspaceState["status"] | "UNKNOWN" =
    !held ? "IDLE" : held.label === confirmedRunId ? simulation.status : "UNKNOWN";
  const computeMs =
    typeof held?.compute_seconds === "number" && Number.isFinite(held.compute_seconds)
      ? Math.round(held.compute_seconds * 1000)
      : null;

  // Extract KPI slots safely
  const kpiLapDelta = kpiData?.kpis?.[0];
  const kpiLateralGrip = kpiData?.kpis?.[1];
  const kpiRearStability = kpiData?.kpis?.[2];
  const kpiAeroVariance = kpiData?.kpis?.[3];
  const kpiCorrelation = kpiData?.kpis?.[4];

  return (
    <div className="w-full bg-[#08080a] text-white selection:bg-signal selection:text-black pt-10 pb-16 px-4 sm:px-6 font-sans">
      <div className="max-w-[1560px] mx-auto space-y-8">
        {/* ── 1. ACTIVE VEHICLE CONTEXT & COMMAND HERO ─────────────────── */}
        <div className="p-6 sm:p-8 rounded-3xl bg-gradient-to-b from-[#131319] via-[#0d0d12] to-[#08080a] border border-white/[0.08] shadow-2xl relative overflow-hidden">
          {/* Subtle aerodynamic glow */}
          <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-signal/5 blur-3xl pointer-events-none" />

          {/* Top Row: Context Identity & Status Badges */}
          <div className="flex flex-wrap items-start justify-between gap-4 pb-6 border-b border-white/[0.08]">
            <div>
              <div className="flex flex-wrap items-center gap-2 mb-2 text-xs font-mono">
                <span className="px-2.5 py-0.5 rounded-md bg-signal/15 border border-signal/40 text-signal font-bold uppercase tracking-wider flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-signal animate-pulse" />
                  Engineering Command Center
                </span>
                <span className="text-zinc-400">•</span>
                <span className="text-signal font-bold">{mode} WORKSPACE</span>
                <span className="text-zinc-400">•</span>
                {/* The context neutralises the built-in session name to "No session" (activeVehicleContext,
                    WorkspaceContext.tsx) and every other surface reads that. This one read the raw state, so a
                    signed-in workspace with nothing loaded printed "Spa FP2 Engineering Investigation" as if it
                    were a session somebody had opened. */}
                <span className="text-gray-400">SESSION: {activeVehicleContext.session}</span>
              </div>

              <h1 className="text-2xl sm:text-4xl font-extrabold text-white tracking-tight">
                {activeVehicleContext.vehicle.toUpperCase()}
              </h1>
              <div className="flex flex-wrap items-center gap-3 text-xs text-gray-400 font-mono mt-2">
                <span>
                  Setup: <strong className="text-white">{activeVehicleContext.setup}</strong>
                  {/* The version is empty until a real setup is loaded; "()" is a label with nothing in it. */}
                  {activeVehicleContext.setupVersion ? ` (${activeVehicleContext.setupVersion})` : ""}
                </span>
                <span>•</span>
                <span>Track: <strong className="text-signal">{activeVehicleContext.track}</strong></span>
                <span>•</span>
                {/* An unversioned build neutralises the model version to "". Printing the label and then nothing
                    reads as a value that failed to load; say that no version is claimed instead. */}
                <span>
                  Model Version:{" "}
                  {activeVehicleContext.modelVersion ? (
                    <strong className="text-signal">{activeVehicleContext.modelVersion}</strong>
                  ) : (
                    <strong className="text-gray-400">not set</strong>
                  )}
                </span>
                <span>•</span>
                <span>Telemetry Session: <strong className="text-rose-400">{activeVehicleContext.telemetrySession}</strong></span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <button
                onClick={refreshBackendData}
                disabled={healthLoading}
                className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-mono text-gray-300 flex items-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer"
                title="Refresh real vehicle telemetry & solver states"
              >
                <RefreshCw size={12} className={healthLoading ? "animate-spin" : ""} />
                <span>Sync APIs</span>
              </button>

              {/* The badge prints its score beside the tier, so a missing correlation is passed as
                  null and the badge leaves the parentheses out. `|| 0` printed "(0%)": a correlation
                  of zero, which is a measurement the payload never made. */}
              <ValidationBadge
                status={gateState(healthData?.validation_health.status)}
                score={healthData?.validation_health.correlation_pct ?? null}
                size="md"
              />

              <Link
                href="/investigate"
                className="px-4 py-2 rounded-xl bg-signal text-carbon font-bold font-mono text-xs hover:brightness-110 transition-all flex items-center gap-1.5 shadow-[0_0_15px_rgba(200,240,75,0.25)]"
              >
                <span>Investigation Room</span>
                <ArrowRight size={14} />
              </Link>
            </div>
          </div>

          {/* Core Operating Deltas Grid (Real Backend Values with Zero Fabrication) */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-6">
            <EngineeringMetric
              label={kpiLapDelta?.label || "Lap Time Delta"}
              value={kpiLapDelta?.value ?? null}
              unit={kpiLapDelta?.unit || "s"}
              state={kpiLapDelta?.state}
              emptyReason={healthError ?? kpiLapDelta?.empty_reason}
              delta={kpiLapDelta?.delta}
              provenance={kpiLapDelta?.provenance}
              loading={kpisLoading}
            />

            <EngineeringMetric
              label={kpiLateralGrip?.label || "Peak Lateral Grip"}
              value={kpiLateralGrip?.value ?? null}
              unit={kpiLateralGrip?.unit || "G"}
              state={kpiLateralGrip?.state}
              emptyReason={healthError ?? kpiLateralGrip?.empty_reason}
              delta={kpiLateralGrip?.delta}
              provenance={kpiLateralGrip?.provenance}
              loading={kpisLoading}
            />

            <EngineeringMetric
              label={kpiRearStability?.label || "Rear Stability (Entry)"}
              value={kpiRearStability?.value ?? null}
              unit={kpiRearStability?.unit || "%"}
              state={kpiRearStability?.state}
              emptyReason={healthError ?? kpiRearStability?.empty_reason}
              delta={kpiRearStability?.delta}
              provenance={kpiRearStability?.provenance}
              loading={kpisLoading}
            />

            <EngineeringMetric
              label={kpiAeroVariance?.label || "Aero Platform Variance"}
              value={kpiAeroVariance?.value ?? null}
              unit={kpiAeroVariance?.unit || "mm"}
              state={kpiAeroVariance?.state}
              emptyReason={healthError ?? kpiAeroVariance?.empty_reason}
              delta={kpiAeroVariance?.delta}
              provenance={kpiAeroVariance?.provenance}
              loading={kpisLoading}
            />

            <EngineeringMetric
              label={kpiCorrelation?.label || "Model Correlation"}
              value={kpiCorrelation?.value ?? null}
              unit={kpiCorrelation?.unit || "%"}
              state={kpiCorrelation?.state}
              emptyReason={healthError ?? kpiCorrelation?.empty_reason}
              delta={kpiCorrelation?.delta}
              provenance={kpiCorrelation?.provenance}
              loading={kpisLoading}
            />
          </div>
        </div>

        {/* ── 2. VEHICLE HEALTH MATRIX (6 BACKEND INDICATORS) ──────────── */}
        <EngineeringCard
          title="Vehicle Health Matrix"
          subtitle="Real-time multi-subsystem engineering health evaluated by deterministic backend rules"
          badge={<EvidenceBadge state={streamMeasured ? "MEASURED" : "UNVALIDATED"} size="xs" />}
        >
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {/* 1. Model Confidence Score */}
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span className="text-xs font-mono uppercase text-gray-400">Confidence</span>
                  <WhyButton
                    title="Model Confidence Score"
                    provenance={{
                      result: mc?.score != null ? `${mc.score}%` : null,
                      source: mc?.model ? `Model validity report (${mc.model})` : null,
                      method: mc?.summary ?? null,
                      modelVersion: modelVersion || null,
                      solver: null,
                      backend: null,
                      validation: mc ? gateState(mc.status) : null,
                      confidence: mc?.score != null ? mc.score / 100 : null,
                    }}
                  />
                </div>
                <div className="font-bold text-white font-mono leading-tight break-words [overflow-wrap:anywhere] text-[clamp(0.72rem,1.15vw,0.95rem)]">
                  {mc?.score != null ? `${mc.score}%` : notReported}
                </div>
              </div>
              <div className="mt-2 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs font-mono">
                <span className={gateState(mc?.status) === "VALIDATED" ? "text-signal font-bold" : "text-signal"}>
                  {mc?.band ?? notReported}
                </span>
                <span className="text-zinc-400">
                  {mc?.checks_pass != null && mc?.checks_total != null ? `${mc.checks_pass}/${mc.checks_total}` : notReported}
                </span>
              </div>
            </div>

            {/* 2. Telemetry Freshness */}
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span className="text-xs font-mono uppercase text-gray-400">Telemetry</span>
                  <WhyButton
                    title="Telemetry Freshness"
                    provenance={{
                      result: tf?.status ?? null,
                      source: tf?.dataset_name ?? tf?.session_id ?? null,
                      method: tf ? "Gateway counters from GET /telemetry/stats" : null,
                      modelVersion: null,
                      solver: null,
                      backend: null,
                      validation: null,
                      confidence: null,
                      inputs: counters({
                        "Packets received": tf?.packets_received,
                        "Packets valid": tf?.packets_valid,
                        "Dropped": tf?.dropped_packets,
                        "Rate (Hz)": tf?.rate_hz,
                      }),
                      limitations: tf
                        ? ["The stats payload carries no channel count and no nominal sample rate; the rate shown is the packet rate the gateway reports now."]
                        : undefined,
                    }}
                  />
                </div>
                <div className="font-bold text-white font-mono leading-tight break-words [overflow-wrap:anywhere] text-[clamp(0.72rem,1.15vw,0.95rem)]">
                  {tf?.rate_hz != null ? `${tf.rate_hz} Hz` : tf?.status === "IDLE" ? "IDLE" : notReported}
                </div>
              </div>
              <div className="mt-2 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs font-mono">
                <span className={tf?.status === "STREAMING" ? "text-signal font-bold" : "text-gray-400"}>
                  {tf?.status ?? notReported}
                </span>
                <span className="text-zinc-400">
                  {tf?.channels_count != null
                    ? `${tf.channels_count} Ch`
                    : tf?.packets_received != null
                      ? `${tf.packets_received} pkt`
                      : notReported}
                </span>
              </div>
            </div>

            {/* 3. Simulation Health */}
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span className="text-xs font-mono uppercase text-gray-400">Solver Status</span>
                  <WhyButton
                    title="Simulation Health"
                    provenance={{
                      result: sh?.verdict ?? null,
                      source: sh?.last_run_label ? `Run ${sh.last_run_label}` : null,
                      method: sh?.headline ?? null,
                      modelVersion: modelVersion || null,
                      solver: null,
                      backend: null,
                      validation: sh?.status ?? null,
                      confidence: null,
                      limitations: [
                        "The run decision payload carries a verdict, a headline and the checks that did not pass. It carries no convergence residual and no solver or backend name, so those slots say not reported.",
                      ],
                    }}
                  />
                </div>
                <div className="font-bold text-white font-mono leading-tight break-words [overflow-wrap:anywhere] text-[clamp(0.72rem,1.15vw,0.95rem)]">
                  {sh?.status ?? notReported}
                </div>
              </div>
              <div className="mt-2 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs font-mono">
                <span className={sh?.status === "HEALTHY" ? "text-signal font-bold" : "text-signal"}>
                  {sh?.verdict ?? notReported}
                </span>
                <span className="text-zinc-400">
                  {sh?.last_run_label ?? notReported}
                </span>
              </div>
            </div>

            {/* 4. Validation Health */}
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span className="text-xs font-mono uppercase text-gray-400">V&V Suite</span>
                  <WhyButton
                    title="Validation Suite"
                    provenance={{
                      result: vh?.correlation_pct != null ? `${vh.correlation_pct}%` : null,
                      source: vh ? "Verification & Validation suite (POST /vnv/run)" : null,
                      method:
                        vh && vh.cases_passed != null && vh.cases_total != null
                          ? `${vh.cases_passed} of ${vh.cases_total} cases passed`
                          : null,
                      modelVersion: modelVersion || null,
                      solver: null,
                      backend: null,
                      validation: vh ? gateState(vh.status) : null,
                      confidence: null,
                    }}
                  />
                </div>
                <div className="font-bold text-white font-mono leading-tight break-words [overflow-wrap:anywhere] text-[clamp(0.72rem,1.15vw,0.95rem)]">
                  {vh?.correlation_pct != null ? `${vh.correlation_pct}%` : "NO TELEMETRY DATASET"}
                </div>
              </div>
              <div className="mt-2 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs font-mono">
                <span className={gateState(vh?.status) === "VALIDATED" ? "text-signal font-bold" : "text-signal"}>
                  {vh ? gateState(vh.status) : notReported}
                </span>
                <span className="text-zinc-400">
                  {vh?.cases_passed != null && vh?.cases_total != null ? `${vh.cases_passed}/${vh.cases_total}` : notReported}
                </span>
              </div>
            </div>

            {/* 5. Digital Twin Health */}
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span className="text-xs font-mono uppercase text-gray-400">Digital Twin</span>
                  <WhyButton
                    title="Digital Twin State"
                    provenance={{
                      result: dt?.status ?? null,
                      // "active" was an id nothing had assigned: a twin that does not exist yet is "none".
                      source: dt?.twin_id ? `Twin ${dt.twin_id}` : null,
                      method:
                        dt?.calibration_count != null
                          ? `${dt.calibration_count} calibrations recorded on this twin`
                          : null,
                      modelVersion: modelVersion || null,
                      solver: null,
                      backend: null,
                      validation: dt?.status ?? null,
                      confidence: dt?.confidence ?? null,
                    }}
                  />
                </div>
                <div className="font-bold text-white font-mono leading-tight break-words [overflow-wrap:anywhere] text-[clamp(0.72rem,1.15vw,0.95rem)]">
                  {dt?.identified_freq_hz != null ? `${dt.identified_freq_hz} Hz` : notReported}
                </div>
              </div>
              <div className="mt-2 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs font-mono">
                <span className="text-signal font-bold">{dt ? gateState(dt.status) : notReported}</span>
                <span className="text-zinc-400">
                  {dt?.calibration_count != null ? `${dt.calibration_count} Calibrations` : notReported}
                </span>
              </div>
            </div>

            {/* 6. Operating Envelope */}
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span className="text-xs font-mono uppercase text-gray-400">Envelope</span>
                  <WhyButton
                    title="Operating Envelope"
                    provenance={{
                      result: oe?.status ?? null,
                      source: null,
                      method: null,
                      modelVersion: null,
                      solver: null,
                      backend: null,
                      validation: null,
                      confidence: null,
                      limitations: [
                        "No endpoint this card reads runs an operating-envelope check. Nothing on this tile is evidence that the car is inside one.",
                      ],
                    }}
                  />
                </div>
                <div className="font-bold text-white font-mono leading-tight break-words [overflow-wrap:anywhere] text-[clamp(0.72rem,1.15vw,0.95rem)]">
                  {oe?.travel_utilization_pct != null ? `${oe.travel_utilization_pct}% Used` : notReported}
                </div>
              </div>
              <div className="mt-2 pt-2 border-t border-white/5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs font-mono">
                <span className="text-signal font-bold">{oe?.status ?? notReported}</span>
                <span className="text-zinc-400">
                  {oe?.slip_envelope_safe === null || oe?.slip_envelope_safe === undefined
                    ? notReported
                    : oe.slip_envelope_safe
                      ? "Slip envelope safe"
                      : "Slip envelope breached"}
                </span>
              </div>
            </div>
          </div>
        </EngineeringCard>

        {/* ── ENGINEERING HYPOTHESIS & EXPERIMENTATION HUB ───────────────── */}
        <div className="p-6 rounded-3xl bg-gradient-to-r from-signal/20 via-[#0e0e14] to-blue-950/20 border border-signal/30 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs font-bold text-signal uppercase tracking-wider font-mono flex items-center gap-1.5">
                <Sparkles size={14} className="text-signal" />
                Engineering Hypothesis & Experimentation Hub
              </div>
              <h2 className="text-xl font-extrabold text-white mt-0.5">
                Transforming &quot;Run a Simulation&quot; into &quot;Test an Engineering Hypothesis&quot;
              </h2>
              <p className="text-xs text-gray-400 mt-1 max-w-3xl">
                Start with an engineering question, define parametric variations, compute non-dominated Pareto tradeoffs, and discover why candidate setups perform better with rigorous causality.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
            {/* 1-Click Experiment Builder */}
            <Link
              href="/experiment"
              className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 hover:border-signal/50 hover:bg-signal/5 transition-all group flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-signal/20 text-signal border border-signal/30">
                    STAGE 02: EXPERIMENT
                  </span>
                  <ArrowRight size={14} className="text-zinc-400 group-hover:text-signal transition-transform group-hover:translate-x-1" />
                </div>
                <div className="text-sm font-bold text-white group-hover:text-signal transition-colors">
                  1-Click Experiment Builder
                </div>
                <p className="text-xs text-gray-400 mt-1 leading-relaxed">
                  Convert questions like <em>&quot;What happens if front roll stiffness increases by 10%?&quot;</em> into an automated 7-step pipeline with SHA-256 provenance tracking.
                </p>
              </div>
              <div className="pt-2 border-t border-white/5 flex items-center justify-between text-xs font-mono text-zinc-400">
                <span>Automated ODE solve_ivp</span>
                <span className="text-signal font-bold">[ TEST HYPOTHESIS ]</span>
              </div>
            </Link>

            {/* Deep Comparative Intelligence */}
            <Link
              href="/compare"
              className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 hover:border-signal/50 hover:bg-black/30 transition-all group flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-black/30 text-signal border border-signal/30">
                    STAGE 04: COMPARE
                  </span>
                  <ArrowRight size={14} className="text-zinc-400 group-hover:text-signal transition-transform group-hover:translate-x-1" />
                </div>
                <div className="text-sm font-bold text-white group-hover:text-signal transition-colors">
                  Comparative Intelligence
                </div>
                <p className="text-xs text-gray-400 mt-1 leading-relaxed">
                  Explicitly answers <em>&quot;Why is B better than A?&quot;</em> with What Changed, What Improved, Mandatory Tradeoffs, and Epistemic Causality.
                </p>
              </div>
              <div className="pt-2 border-t border-white/5 flex items-center justify-between text-xs font-mono text-zinc-400">
                <span>Exposes Tradeoffs</span>
                <span className="text-signal font-bold">[ COMPARE A vs B ]</span>
              </div>
            </Link>

            {/* Multi-Objective Pareto Optimizer */}
            <Link
              href="/optimize"
              className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 hover:border-signal/50 hover:bg-black/30 transition-all group flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-black/30 text-signal border border-signal/30">
                    STAGE 05: OPTIMIZE
                  </span>
                  <ArrowRight size={14} className="text-zinc-400 group-hover:text-signal transition-transform group-hover:translate-x-1" />
                </div>
                <div className="text-sm font-bold text-white group-hover:text-signal transition-colors">
                  Pareto Frontier Optimizer
                </div>
                <p className="text-xs text-gray-400 mt-1 leading-relaxed">
                  Batch tests candidate setups across Ride Comfort vs Grip Consistency, identifies non-dominated candidates, and pinpoints the compromise.
                </p>
              </div>
              <div className="pt-2 border-t border-white/5 flex items-center justify-between text-xs font-mono text-zinc-400">
                <span>Non-Dominated Sort</span>
                <span className="text-signal font-bold">[ VIEW FRONTIER ]</span>
              </div>
            </Link>
          </div>
        </div>

        {/* ── 3. ENGINEERING QUESTIONS SECTION (Real Backend Persistence) ─────────────────── */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div>
              <div className="text-xs font-bold text-signal uppercase tracking-wider font-mono flex items-center gap-1.5">
                <AlertTriangle size={13} /> Active Engineering Questions & Anomaly Feed
              </div>
              <h2 className="text-xl font-extrabold text-white mt-0.5">
                Prioritized Vehicle Dynamics Questions
              </h2>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs font-mono text-gray-400">
                {questions.length} questions registered in database
              </span>
              <button
                onClick={() => setIsCreateModalOpen(true)}
                className="px-3.5 py-1.5 rounded-xl bg-signal text-carbon font-bold font-mono text-xs hover:brightness-110 transition-all flex items-center gap-1.5 shadow-[0_0_15px_rgba(200,240,75,0.25)] cursor-pointer"
              >
                <Plus size={13} />
                <span>NEW ENGINEERING QUESTION</span>
              </button>
            </div>
          </div>

          <div className="space-y-4">
            {questionsLoading ? (
              <div className="p-8 rounded-2xl bg-white/[0.02] border border-white/10 text-center font-mono text-gray-400 text-xs animate-pulse">
                Loading engineering questions...
              </div>
            ) : questions.length > 0 ? (
              questions.map((q) => (
                <EngineeringQuestion
                  key={q.question_id || q.id}
                  question={{
                    id: q.question_id,
                    title: q.title,
                    severity: q.severity,
                    timestamp: new Date(q.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                    affectedSubsystem: q.context?.subsystem || (q.vehicle_id || "Vehicle Dynamics"),
                    evidence: (q.linked_evidence || []).map((e: any) => ({
                      label: e.label || "Metric",
                      value: e.value || "N/A",
                      residual: e.residual || undefined,
                    })),
                    currentStatus: q.status as any,
                    recommendedNextAction: q.context?.recommended_action || "Perform parametric sweep in ODE solver.",
                    investigationRoute: `/investigate?id=${encodeURIComponent(q.question_id)}`,
                  }}
                />
              ))
            ) : (
              <div className="p-8 rounded-2xl bg-white/[0.02] border border-white/10 text-center font-mono text-gray-400 text-xs space-y-3">
                <div>NO ACTIVE ENGINEERING QUESTIONS LOGGED</div>
                <button
                  onClick={() => setIsCreateModalOpen(true)}
                  className="px-3 py-1.5 rounded-lg bg-signal/10 border border-signal/30 text-signal font-bold hover:bg-signal/20 transition-all cursor-pointer"
                >
                  + Log First Engineering Question
                </button>
              </div>
            )}
          </div>
        </div>

        {/* ── 4. 6-STAGE WORKFLOW PROGRESSION CHAIN ────────────────────── */}
        <div className="p-4 rounded-3xl bg-white/[0.02] border border-white/[0.06]">
          <div className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3 px-2 flex items-center justify-between font-mono">
            <span>Engineering Decision Progression Chain</span>
            <span className="text-signal text-xs font-bold">STATEFUL PIPELINE</span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-6 gap-2 font-mono">
            {chainStages.map((step) => (
              <Link
                key={step.num}
                href={step.href}
                className={`p-3 rounded-2xl border transition-all flex flex-col justify-between ${
                  step.active
                    ? "bg-black/30 border-signal/50 shadow-[0_0_15px_rgba(168,85,247,0.2)]"
                    : "bg-white/[0.02] border-white/[0.06] hover:border-signal/40 hover:bg-white/[0.04]"
                }`}
              >
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className={step.active ? "text-signal font-bold" : "text-zinc-400"}>
                    {step.num}
                  </span>
                  <EvidenceBadge state={step.badge} size="xs" />
                </div>
                <div>
                  <div className="text-xs font-bold text-white">{step.name}</div>
                  <div className="text-xs text-gray-400 mt-0.5 truncate font-sans">{step.desc}</div>
                </div>
              </Link>
            ))}
          </div>
        </div>

        {/* ── 5. INTERACTIVE ENGINEERING EVIDENCE GRAPH ────────────────── */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div>
              <div className="text-xs font-bold text-signal uppercase tracking-wider font-mono flex items-center gap-1.5">
                <Layers size={13} /> Engineering Evidence Lineage Graph
              </div>
              <h2 className="text-xl font-extrabold text-white mt-0.5">
                Cryptographic Artifact & Physics Lineage
              </h2>
            </div>
            <div className="text-xs text-gray-400 font-mono">
              Consumes real database relationships (runs, twins, proposals, audits)
            </div>
          </div>

          {/* The graph roots on a run the registry returned, never on the id the browser remembered.
              "RUN-BASELINE" was a run id nothing had produced; RUN-E7A13738 was worse, a real id the
              database had since reset, which the page kept printing after the run was deleted. With
              no run to root on the graph is not hidden: the card says what it is missing and why. */}
          {held ? (
            <EvidenceGraph
              vehicleRef={vehicle.name}
              setupRef={setup.name}
              runLabel={held.label}
            />
          ) : (
            <div className="p-8 rounded-3xl bg-white/[0.02] border border-white/[0.06] text-center font-mono text-xs space-y-2">
              <div className="text-gray-300 font-bold uppercase tracking-wider">No run loaded</div>
              <p className="text-zinc-400 max-w-md mx-auto font-sans">
                {runsLoading
                  ? "Reading the run registry…"
                  : runsError
                  ? "The run registry could not be read, so this page has no run to root on. That is not the same as having none: retry when the backend answers."
                  : "The evidence graph roots on a simulation run, and the registry returned none for this account. Run a solve and the lineage appears here."}
              </p>
            </div>
          )}
        </div>

        {/* ── 6. ACTIVE EXPERIMENTS & RECENT DECISIONS SPLIT ────────────── */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Column: Real Simulation Runs & Solver Status */}
          <div className="lg:col-span-6 space-y-4">
            <EngineeringCard
              title="Active Solvers & Running Experiments"
              subtitle="Real numerical runs from simulation repository"
              badge={
                runsLoading ? null : <EvidenceBadge state={held ? "SIMULATED" : "UNVALIDATED"} size="xs" />
              }
              actions={
                <Link
                  href="/report"
                  className="text-xs font-mono text-signal hover:underline flex items-center gap-1"
                >
                  <span>All Runs</span>
                  <ExternalLink size={12} />
                </Link>
              }
            >
              <div className="space-y-3 font-mono text-xs">
                {/* Every line below is read from the run this card is holding, or says the run did
                    not report it. It used to read: status COMPLETED whenever any run was listed, the
                    literal "Residual < 1e-6 across window", a literal 38 ms, and the workspace's
                    remembered run id - four typed claims, one of them about a run that did not exist. */}
                <SimulationStatus
                  solverName={simulation.solverInfo.solver}
                  status={runsLoading ? "UNKNOWN" : solverState}
                  convergence={null}
                  executionTimeMs={computeMs}
                  lastRunLabel={runsLoading ? null : held?.label ?? null}
                />

                <div className="space-y-2">
                  <div className="text-xs text-gray-400 uppercase font-bold tracking-wider">
                    Recent Immutable Run Artifacts:
                  </div>
                  {runsLoading ? (
                    <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] text-center text-xs text-zinc-400 font-mono">
                      READING RUN REGISTRY…
                    </div>
                  ) : recentRuns.length > 0 ? (
                    recentRuns.map((r, i) => (
                      <Link
                        key={i}
                        href={`/report?run_id=${encodeURIComponent(r.label)}`}
                        className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-signal/40 flex items-center justify-between transition-all block"
                      >
                        <div>
                          <div className="font-bold text-white text-xs">{r.label}</div>
                          <div className="text-xs text-gray-400 font-sans mt-0.5">
                            {r.title || `${r.simulation_type} solver run`}
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-zinc-400">{r.result_hash?.substring(0, 12)}</span>
                        </div>
                      </Link>
                    ))
                  ) : (
                    <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] text-center text-xs text-zinc-400 font-mono">
                      {runsError ? "RUN REGISTRY UNREADABLE - no list of runs was returned" : "NO IMMUTABLE RUN ARTIFACTS RECORDED"}
                    </div>
                  )}
                </div>
              </div>
            </EngineeringCard>
          </div>

          {/* Right Column: Real Engineering Decisions & Proposals */}
          <div className="lg:col-span-6 space-y-4">
            <EngineeringCard
              title="Recent Engineering Decisions & Proposals"
              subtitle="Cryptographically signed setup modifications and approvals"
              badge={<EvidenceBadge state={kpiData?.active_decision?.status === "APPROVED" ? "APPROVED" : "UNVALIDATED"} size="xs" />}
              actions={
                <Link
                  href="/setup-sensitivity"
                  className="text-xs font-mono text-signal hover:underline flex items-center gap-1"
                >
                  <span>Setup Diff</span>
                  <ExternalLink size={12} />
                </Link>
              }
            >
              <div className="space-y-4">
                {kpiData?.active_decision?.decision_id ? (
                  <DecisionCard
                    decision={{
                      // The payload has no run label for this decision; the id is a decision id, and
                      // the card used to print it after the word "Run".
                      runLabel: null,
                      // GET /questions/kpis/command-center returns a decision lifecycle status
                      // (PROPOSED / APPROVED / REJECTED) and no run verdict, so the banner has no
                      // verdict to print. It used to print WARNING for anything not APPROVED, which
                      // turned "nobody has approved this yet" into a finding about the setup.
                      verdict: null,
                      headline: kpiData.active_decision.headline || "Engineering Decision",
                      primaryReason: kpiData.active_decision.reason,
                      layers: {
                        evidence: [],
                        // This payload carries no params hash and no result hash.
                        // "canonical-hash-verified" and "verified" were the card vouching for itself.
                        raw_data: {},
                      },
                      proposalId: kpiData.active_decision.decision_id,
                      approvalStatus: kpiData.active_decision.status,
                      approvedRole: kpiData.active_decision.approver,
                      approvalSignature: kpiData.active_decision.approval_signature,
                    }}
                  />
                ) : (
                  <div className="p-6 rounded-2xl bg-white/[0.02] border border-white/10 text-center space-y-3 font-mono">
                    <div className="text-xs text-gray-400 font-bold uppercase tracking-wider">Formal Decision Gate</div>
                    <div className="text-sm font-bold text-gray-300">AWAITING SIGNED DECISION</div>
                    <p className="text-xs text-zinc-400 max-w-sm mx-auto">
                      No cryptographically signed setup modification recorded for this vehicle. Complete an investigation and propose a setup change to register a formal decision.
                    </p>
                    <Link
                      href="/investigate"
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-signal/10 border border-signal/30 text-signal text-xs font-bold hover:bg-signal/20 transition-all"
                    >
                      <span>Launch Investigation</span>
                      <ArrowRight size={12} />
                    </Link>
                  </div>
                )}
              </div>
            </EngineeringCard>
          </div>
        </div>

        {/* ── 7. LATEST TRACK SESSIONS & TELEMETRY STREAMING ───────────── */}
        <EngineeringCard
          title="Telemetry Session & High-Frequency Stream Gateway"
          subtitle="Direct MoTeC / AiM DAQ ingestion with synchronized crosshair cursor inspection"
          badge={<EvidenceBadge state={telemetryLoaded ? "MEASURED" : "UNVALIDATED"} size="xs" />}
        >
          {/* The title named a session and a lap segment nothing had recorded. It reads the workspace's
              neutralised telemetry session, so with nothing loaded it says so - and the empty state
              underneath it then agrees instead of contradicting it. */}
          <TelemetryChart
            title={
              activeVehicleContext.telemetrySession === "No telemetry session"
                ? "No telemetry session loaded"
                : `Active Telemetry Session: ${activeVehicleContext.telemetrySession}`
            }
            channelName="Rear Damper Travel RL (mm)"
            unit="mm"
            showResiduals={true}
          />
        </EngineeringCard>
      </div>

      {/* ── INGEST NEW ENGINEERING QUESTION MODAL ───────────────────── */}
      {isCreateModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in duration-150"
        >
          <div className="bg-[#111116] border border-white/10 rounded-2xl max-w-lg w-full p-6 shadow-2xl relative text-white">
            <div className="flex items-center justify-between pb-3 border-b border-white/10 mb-4 font-mono">
              <span className="text-xs font-bold text-signal uppercase tracking-wider flex items-center gap-1.5">
                <AlertTriangle size={14} /> Ingest Engineering Question
              </span>
              <button
                onClick={() => setIsCreateModalOpen(false)}
                className="text-gray-400 hover:text-white text-xs cursor-pointer p-1"
                aria-label="Close"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateQuestion} className="space-y-4 font-mono text-xs">
              <div>
                <label htmlFor="question-title" className="block text-gray-400 mb-1">Problem Title</label>
                <input
                  id="question-title"
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="e.g. Rear Damping Correlation Degraded in Turn 9"
                  className="w-full px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-white focus:border-signal focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="question-symptom" className="block text-gray-400 mb-1">Observed Symptom / Hypothesis</label>
                <textarea
                  id="question-symptom"
                  required
                  rows={3}
                  value={newText}
                  onChange={(e) => setNewText(e.target.value)}
                  placeholder="Describe the physical anomaly, telemetry divergence, or engineering hypothesis..."
                  className="w-full px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-white focus:border-signal focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="question-severity" className="block text-gray-400 mb-1">Severity</label>
                  <select
                    id="question-severity"
                    value={newSeverity}
                    onChange={(e) => setNewSeverity(e.target.value as any)}
                    className="w-full px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-white focus:border-signal focus:outline-none"
                  >
                    <option value="CRITICAL">CRITICAL</option>
                    <option value="WARNING">WARNING</option>
                    <option value="INFO">INFO</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="question-subsystem" className="block text-gray-400 mb-1">Affected Subsystem</label>
                  <input
                    id="question-subsystem"
                    type="text"
                    value={newSubsystem}
                    onChange={(e) => setNewSubsystem(e.target.value)}
                    placeholder="e.g. Rear Damper / Aero"
                    className="w-full px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-white focus:border-signal focus:outline-none"
                  />
                </div>
              </div>

              {createError && (
                <div className="p-2.5 rounded-xl bg-rose-950/40 border border-rose-500/40 text-rose-300 text-xs">
                  {createError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-3 border-t border-white/10">
                <button
                  type="button"
                  onClick={() => setIsCreateModalOpen(false)}
                  className="px-3.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-gray-300 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isCreating}
                  className="px-4 py-1.5 rounded-xl bg-signal text-carbon font-bold hover:brightness-110 disabled:opacity-50 cursor-pointer flex items-center gap-1.5"
                >
                  {isCreating ? "Ingesting..." : "Create & Launch Investigation"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
