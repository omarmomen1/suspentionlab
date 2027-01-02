"use client";

import { useState, useEffect, useCallback, Suspense } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, XCircle, Lock, RefreshCw } from "lucide-react";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import DatasetAttribution from "../../components/studio/DatasetAttribution";
import { SecondaryButton } from "../../components/studio/analysis/FormField";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { SETUP_ENG_INVENTORY, SETUP_ENG_PANELS } from "../../components/studio/inventories-setup-analysis";
import { CockpitNumber, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { apiFetch } from "../../lib/api";
import PlanGate from "../../components/PlanGate";
import { verdictStatusFor } from "../../lib/runRefusal";

// ─── Helpers ─────────────────────────────────────────────────────────────────

function formatMetricName(metric: string): string {
  switch (metric) {
    case "peak_roll_angle_deg": return "Peak chassis roll angle";
    case "max_suspension_travel_mm":
    case "front_susp_travel_mm": return "Front suspension travel";
    case "peak_lateral_accel_g":
    case "front_lat_accel_g": return "Front lateral acceleration";
    case "yaw_rate_rmse_radps": return "Yaw rate tracking RMSE";
    default: return metric.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  }
}

function formatMetricUnit(metric: string): string {
  if (metric.includes("deg") || metric.includes("roll")) return "°";
  if (metric.includes("mm") || metric.includes("travel")) return " mm";
  if (metric.includes("accel") || metric.endsWith("_g")) return " G";
  if (metric.includes("rmse") || metric.includes("radps")) return " rad/s";
  return "";
}

const FAILURE_MODES = [
  "unidentifiable_parameter_selected",
  "partially_identifiable_without_uncertainty",
  "setup_violates_physical_bounds",
  "setup_violates_validity_domain",
  "solver_failure",
  "optimizer_failure",
  "candidate_outside_model_envelope",
  "validation_failure",
  "holdout_leakage",
  "missing_provenance",
  "stale_model",
  "conflicting_objectives",
  "no_feasible_setup",
  "track_prediction_unavailable",
];

// ─── Page ────────────────────────────────────────────────────────────────────

export default function SetupEngineeringPage() {
  return (
    <Suspense fallback={null}>
      <PlanGate required="PRO" feature="Setup Engineering (14-DOF production ODE)">
        <SetupEngineeringInner />
      </PlanGate>
    </Suspense>
  );
}

function SetupEngineeringInner() {
  const [manifest, setManifest] = useState<any>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [running, setRunning] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedFailure, setSelectedFailure] = useState<string>("unidentifiable_parameter_selected");
  const [failureDiagnostic, setFailureDiagnostic] = useState<any>(null);
  const [diagnoseError, setDiagnoseError] = useState<string | null>(null);
  const [ranAt, setRanAt] = useState<string | null>(null);
  const layers = useStudioLayers("setup-engineering");
  const [activePanel, setActivePanel] = useState<string>(SETUP_ENG_PANELS[0]?.id ?? "");

  const fetchManifest = useCallback(() => {
    setLoading(true);
    setError(null);
    apiFetch("/api/v1/setup-engineering/manifest")
      .then((res: Response) => {
        if (!res.ok) throw new Error(`Manifest not available (HTTP ${res.status})`);
        return res.json();
      })
      .then((data: any) => {
        setManifest(data);
        setRanAt(data?.execution_timestamp_iso ?? null);
        setLoading(false);
      })
      .catch((err: any) => {
        setManifest(null);
        setError(err?.message || "Failed to load the setup engineering manifest");
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    fetchManifest();
  }, [fetchManifest]);

  const runWorkflow = useCallback(() => {
    setRunning(true);
    setError(null);
    apiFetch("/api/v1/setup-engineering/execute-workflow", { method: "POST" })
      .then((res: Response) => {
        if (!res.ok) throw new Error(`Workflow execution failed (HTTP ${res.status})`);
        return res.json();
      })
      .then(() => {
        setRunning(false);
        fetchManifest();
      })
      .catch(() => {
        setRunning(false);
        setError("The workflow could not run. No manifest was written; the server logged the cause.");
      });
  }, [fetchManifest]);

  const handleDiagnose = (failureType: string) => {
    setSelectedFailure(failureType);
    setDiagnoseError(null);
    apiFetch("/api/v1/setup-engineering/diagnose-failure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ failure_type: failureType }),
    })
      .then((res: Response) => {
        if (!res.ok) throw new Error(`Diagnosis failed (HTTP ${res.status})`);
        return res.json();
      })
      .then((data: any) => setFailureDiagnostic(data))
      .catch(() => {
        setFailureDiagnostic(null);
        setDiagnoseError("The diagnosis could not be loaded. Select the failure again to retry.");
      });
  };

  // The manifest is either an EMPTY placeholder (state: "EMPTY", all stages null)
  // or a populated workflow bundle. Only a populated bundle drives the display.
  const populated = !!manifest?.problem;
  const busy = loading || running;

  const base = manifest?.problem?.baseline_metric ?? {};
  const simMetrics = manifest?.simulation?.metrics ?? manifest?.comparison?.candidate_metrics ?? {};
  const validation = manifest?.validation ?? {};
  const decision = manifest?.decision ?? {};
  const approval = manifest?.approval ?? {};
  const comparison = manifest?.comparison ?? {};
  const prediction = manifest?.prediction ?? {};
  const reconciliation = manifest?.reconciliation ?? {};
  const gate = manifest?.parameter_gate ?? {};

  const numbers: CockpitNumber[] = populated ? [
    ...(typeof base.peak_lat_accel_g === "number"
      ? [{ id: "setup-engineering.number.baseline_lat", label: "Observed peak lateral accel", value: base.peak_lat_accel_g.toFixed(2), unit: "G", tone: "ok" as const, hint: "Baseline, measured" }]
      : []),
    ...(typeof simMetrics.peak_roll_angle_deg === "number"
      ? [{ id: "setup-engineering.number.sim_roll", label: "Simulated peak roll, candidate", value: simMetrics.peak_roll_angle_deg.toFixed(2), unit: "°", tone: "ok" as const, hint: "14-DOF ODE" }]
      : []),
    ...(typeof validation.holdout_r2 === "number"
      ? [{ id: "setup-engineering.number.holdout_r2", label: "Holdout R²", value: validation.holdout_r2.toFixed(3), tone: "ok" as const, hint: validation.gate_verdict ? `Gate ${String(validation.gate_verdict).toLowerCase()}` : undefined }]
      : []),
    ...(decision.outcome
      ? [{ id: "setup-engineering.number.decision", label: "Engineering decision", value: String(decision.outcome), tone: (decision.outcome === "ACCEPT" ? "ok" : "bad") as "ok" | "bad", hint: approval.status ? String(approval.status).toLowerCase() : undefined }]
      : []),
  ] : [];

  const rows = populated ? [
    ...(typeof base.peak_lat_accel_g === "number" ? [{ label: "Baseline peak lateral accel", value: base.peak_lat_accel_g.toFixed(2), unit: "G" }] : []),
    ...(typeof base.peak_roll_angle_deg === "number" ? [{ label: "Baseline peak roll", value: base.peak_roll_angle_deg.toFixed(2), unit: "°" }] : []),
    ...(typeof base.front_susp_travel_mm === "number" ? [{ label: "Baseline front travel", value: base.front_susp_travel_mm.toFixed(1), unit: "mm" }] : []),
    ...(typeof simMetrics.peak_roll_angle_deg === "number" ? [{ label: "Candidate simulated roll", value: simMetrics.peak_roll_angle_deg.toFixed(2), unit: "°" }] : []),
    ...(typeof simMetrics.max_suspension_travel_mm === "number" ? [{ label: "Candidate front jounce", value: simMetrics.max_suspension_travel_mm.toFixed(1), unit: "mm" }] : []),
    ...(typeof validation.holdout_r2 === "number"
      ? [{ label: "Holdout R²", value: validation.holdout_r2.toFixed(3) }]
      : validation.gate_verdict === "FAILED"
        ? [{ label: "Holdout R²", value: validation.gate_refusal ? `Not computed: ${validation.gate_refusal}` : "Not computed: the gate refused" }]
        : []),
    ...(Array.isArray(validation.holdout_window) ? [{ label: "Holdout window", value: `${validation.holdout_window[0]} to ${validation.holdout_window[1]}`, unit: "s" }] : []),
    ...(validation.is_zero_leakage !== undefined ? [{ label: "Zero data leakage", value: validation.is_zero_leakage ? "Verified disjoint" : "Unverified" }] : []),
    ...(manifest?.simulation?.solver_version ? [{ label: "Solver", value: String(manifest.simulation.solver_version) }] : []),
    ...(typeof manifest?.simulation?.runtime_s === "number" ? [{ label: "Solver runtime", value: manifest.simulation.runtime_s.toFixed(2), unit: "s" }] : []),
    ...(decision.outcome ? [{ label: "Decision", value: String(decision.outcome) }] : []),
    ...(approval.approver_name ? [{ label: "Approved by", value: String(approval.approver_name) }] : []),
    ...(reconciliation.reconciliation_status ? [{ label: "Reconciliation", value: String(reconciliation.reconciliation_status).replace(/_/g, " ").toLowerCase() }] : []),
  ] : [];

  const visibility = panelVisibility(layers.mode, SETUP_ENG_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const deltas: any[] = Array.isArray(comparison.deltas) ? comparison.deltas : [];
  const treatments = manifest?.experiment?.treatment_variables ?? manifest?.setup?.changed_parameters ?? {};
  const constraints: any[] = Array.isArray(manifest?.experiment?.constraints) ? manifest.experiment.constraints : [];
  const eligible: string[] = Array.isArray(gate.eligible_parameters) ? gate.eligible_parameters : [];
  const needsUncertainty: string[] = Array.isArray(gate.requires_uncertainty) ? gate.requires_uncertainty : [];
  const prohibited: string[] = Array.isArray(gate.prohibited_parameters) ? gate.prohibited_parameters : [];
  const numericallyFailed: string[] = Array.isArray(gate.numerically_failed_parameters) ? gate.numerically_failed_parameters : [];
  const expectedDelta = prediction.expected_delta ?? {};
  const uncertainty = prediction.uncertainty_interval ?? {};
  const lineage: any[] = Array.isArray(manifest?.lineage) ? manifest.lineage : [];

  return (
    <StudioShell
      pageId="setup-engineering"
      title="Setup engineering"
      subtitle="Closed-loop causal experimentation: hypothesis, isolated intervention, sealed validation, track prediction"
      methodLabel="Phase 3L causal workflow"
      status={{ label: busy ? "Working" : error ? "Failed" : populated ? "Computed" : "Not run", tone: busy ? "idle" : error ? "bad" : populated ? "ok" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Run workflow", onClick: runWorkflow, loading: running }}
      secondaryActions={
        <>
          <Link href="/compare" className="rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-gray-300 transition hover:text-white">
            Telemetry compare
          </Link>
          <Link href="/timeline" className="rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-gray-300 transition hover:text-white">
            Engineering timeline
          </Link>
          <SecondaryButton onClick={fetchManifest} disabled={busy}>
            <span className="inline-flex items-center gap-1.5"><RefreshCw size={12} /> Reload artifacts</span>
          </SecondaryButton>
        </>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <VerdictRail
            status={busy && !manifest ? "RUNNING" : error ? verdictStatusFor(error) : populated ? "OK" : "NOT_RUN"}
            statusLabel={busy && !manifest ? "Working" : error ? "Failed" : populated ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="/setup-engineering/manifest"
          >
            <p data-testid="setup-engineering-scope-note" className="text-xs leading-relaxed text-gray-400">
              Each setup claim traces through a sealed chain: observed telemetry, a physical hypothesis,
              an isolated experiment, blind holdout validation, and an approved decision. Nothing here is
              a track result until reconciliation confirms it.
            </p>
            {!populated && !busy && !error && manifest?.message && (
              <p className="mt-3 text-xs leading-relaxed text-gray-400" data-testid="setup-engineering-empty">{manifest.message}</p>
            )}
            {!populated && !busy && !error && (
              <p className="mt-3 text-xs leading-relaxed text-gray-400">
                Running the workflow executes the full Phase 3L pipeline against the telemetry dataset installed on the server.
              </p>
            )}
            {error && (
              <p role="alert" className="mt-3 text-xs leading-snug text-red-300">{error}</p>
            )}
            <DatasetAttribution />
          </VerdictRail>
          {populated && (
            <StudioCard title="Manifest" testId="setup-engineering-manifest-card">
              <dl className="space-y-1 text-xs">
                {manifest?.problem?.problem_id && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Problem</dt><dd className="font-mono text-gray-100">{manifest.problem.problem_id}</dd></div>
                )}
                {manifest?.hypothesis?.hypothesis_id && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Hypothesis</dt><dd className="font-mono text-gray-100">{manifest.hypothesis.hypothesis_id}</dd></div>
                )}
                {manifest?.experiment?.experiment_id && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Experiment</dt><dd className="font-mono text-gray-100">{manifest.experiment.experiment_id}</dd></div>
                )}
                {manifest?.setup?.setup_id && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Candidate setup</dt><dd className="font-mono text-gray-100">{manifest.setup.setup_id}</dd></div>
                )}
                {prediction.prediction_id && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Prediction</dt><dd className="font-mono text-gray-100">{prediction.prediction_id}</dd></div>
                )}
                {reconciliation.reconciliation_id && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Reconciliation</dt><dd className="font-mono text-gray-100">{reconciliation.reconciliation_id}</dd></div>
                )}
                {lineage.length > 0 && (
                  <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Lineage steps</dt><dd className="font-mono text-gray-100">{lineage.length}</dd></div>
                )}
              </dl>
            </StudioCard>
          )}
        </>
      }
      numbersColumn={populated ? { rows } : undefined}
      footer={{ build: "/setup-engineering/manifest", runAt: ranAt, acceptance: null }}
      inventory={SETUP_ENG_INVENTORY}
    >
      <div className="space-y-4">
        {populated && manifest?.benchmark?.label && (
          <div data-testid="benchmark-banner" className="rounded-lg border border-white/20 bg-white/5 p-3 text-sm font-semibold text-white">
            BENCHMARK: {manifest.benchmark.label}
          </div>
        )}
        <StudioCard title="Epistemic chain" testId="setup-engineering-epistemic">
          {!populated ? (
            <div className="flex flex-col items-center justify-center gap-2 py-10 text-xs text-gray-400">
              <p>{busy ? "Loading the setup engineering manifest…" : "No workflow has run yet. Run the workflow to populate the causal chain."}</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Observed fact</p>
                <p className="mt-1 text-xs font-medium text-gray-200">Direct sensor measurements</p>
                <p className="mt-2 text-xs leading-relaxed text-gray-400">
                  {[
                    typeof base.peak_lat_accel_g === "number" ? `Peak lateral ${base.peak_lat_accel_g.toFixed(2)} G` : null,
                    typeof base.peak_roll_angle_deg === "number" ? `roll ${base.peak_roll_angle_deg.toFixed(2)}°` : null,
                    typeof base.front_susp_travel_mm === "number" ? `front travel ${base.front_susp_travel_mm.toFixed(1)} mm` : null,
                  ].filter(Boolean).join(", ") || "Baseline metrics recorded."}
                </p>
              </div>
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Causal hypothesis</p>
                <p className="mt-1 text-xs font-medium text-gray-200">Physical mechanism</p>
                <p className="mt-2 text-xs leading-relaxed text-gray-400">
                  {manifest?.hypothesis?.hypothesis || manifest?.hypothesis?.mechanism || "Recorded in the manifest."}
                </p>
              </div>
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Model inference</p>
                <p className="mt-1 text-xs font-medium text-gray-200">{manifest?.simulation?.solver_version || "Production ODE"}</p>
                {manifest?.benchmark?.label && (
                  <span data-testid="benchmark-label" className="mt-2 inline-block rounded border border-white/20 px-2 py-1 text-xs font-semibold text-white">{manifest.benchmark.label}</span>
                )}
                <p className="mt-2 text-xs leading-relaxed text-gray-400">
                  {[
                    typeof simMetrics.peak_roll_angle_deg === "number" ? `Simulated roll ${simMetrics.peak_roll_angle_deg.toFixed(2)}°` : null,
                    typeof simMetrics.max_suspension_travel_mm === "number" ? `front jounce ${simMetrics.max_suspension_travel_mm.toFixed(1)} mm` : null,
                    typeof validation.holdout_r2 === "number" ? `holdout R² ${validation.holdout_r2.toFixed(3)}` : null,
                  ].filter(Boolean).join(", ") || "Simulation metrics recorded."}
                </p>
              </div>
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Engineering decision</p>
                <p className="mt-1 text-xs font-medium text-gray-200">{manifest?.approval ? "Approved & track-sealed" : "No approval given"}</p>
                <p className="mt-2 text-xs leading-relaxed text-gray-400">
                  {manifest?.approval
                    ? [
                        decision.outcome ? `Decision ${String(decision.outcome).toLowerCase()}` : null,
                        approval.approver_name || decision.author ? `signed by ${approval.approver_name || decision.author}` : null,
                      ].filter(Boolean).join(", ") || "Decision recorded."
                    : "Nobody approved this run and no track test took place."}
                </p>
              </div>
            </div>
          )}
        </StudioCard>

        <StudioCard title="Workflow detail" bodyClassName="p-0">
          <div className="space-y-3 p-2">
            {/* Panel: closed-loop workflow */}
            <section
              id="panel-setup-engineering.panel.workflow"
              data-testid="setup-engineering-panel-workflow"
              className={panelClassName(visibility, "setup-engineering.panel.workflow")}
            >
              {populated && (
                <div className="space-y-3">
                  <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                    <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">
                      Setup delta{comparison.baseline_setup_id ? `, ${comparison.baseline_setup_id}` : ""}{comparison.candidate_setup_id ? ` vs ${comparison.candidate_setup_id}` : ""}
                    </p>
                    {deltas.length > 0 ? (
                      <div className="mt-2 overflow-x-auto">
                        <table className="w-full text-left text-xs text-gray-300">
                          <thead className="border-b border-white/10 uppercase text-gray-500">
                            <tr>
                              <th className="py-2 px-2">Metric</th>
                              <th className="py-2 px-2">Baseline</th>
                              <th className="py-2 px-2">Candidate</th>
                              <th className="py-2 px-2">Measured</th>
                              <th className="py-2 px-2">Delta</th>
                              <th className="py-2 px-2">Delta %</th>
                              <th className="py-2 px-2">95% CI</th>
                              <th className="py-2 px-2">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/5">
                            {deltas.map((d: any, idx: number) => {
                              const unit = formatMetricUnit(String(d.metric));
                              const good = !!d.beneficial;
                              return (
                                <tr key={idx}>
                                  <td className="py-2 px-2 font-medium text-gray-100">{formatMetricName(String(d.metric))}</td>
                                  <td className="py-2 px-2 font-mono">{d.baseline !== undefined ? `${d.baseline}${unit}` : ""}</td>
                                  <td className={`py-2 px-2 font-mono font-semibold ${good ? "text-[#C8F04B]" : "text-gray-200"}`}>{d.candidate !== undefined ? `${d.candidate}${unit}` : ""}</td>
                                  <td className="py-2 px-2 font-mono">{d.measured !== undefined ? `${d.measured}${unit}` : ""}</td>
                                  <td className={`py-2 px-2 font-mono ${good ? "text-[#C8F04B]" : "text-gray-200"}`}>{d.delta_abs !== undefined ? `${d.delta_abs > 0 ? "+" : ""}${d.delta_abs}${unit}` : ""}</td>
                                  <td className={`py-2 px-2 font-mono font-semibold ${good ? "text-[#C8F04B]" : "text-gray-200"}`}>{d.delta_pct !== undefined ? `${d.delta_pct > 0 ? "+" : ""}${Number(d.delta_pct).toFixed(1)}%` : ""}</td>
                                  <td className="py-2 px-2 font-mono text-gray-400">{Array.isArray(d.ci_95) ? `[${d.ci_95[0]}${unit}, ${d.ci_95[1]}${unit}]` : ""}</td>
                                  <td className="py-2 px-2">
                                    <span className={`rounded border px-2 py-0.5 text-xs ${good ? "border-[#C8F04B]/30 bg-[#C8F04B]/10 text-[#C8F04B]" : "border-white/10 bg-white/5 text-gray-300"}`}>
                                      {good ? "Beneficial" : d.validity_status || "Valid"}
                                    </span>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="mt-2 text-xs text-gray-400">No comparison deltas recorded.</p>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                    <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Isolated treatment variables</p>
                      <div className="mt-2 space-y-1.5 text-xs">
                        {Object.entries(treatments).map(([key, val]: [string, any]) => (
                          <div key={key} className="flex items-baseline justify-between gap-2 border-b border-white/5 pb-1">
                            <span className="font-mono text-gray-300">{key}</span>
                            <span className="font-mono font-semibold text-[#C8F04B]">
                              {typeof val === "object" && val !== null
                                ? `${val.candidate ?? val.baseline}${typeof val.delta_pct === "number" ? ` (${val.delta_pct > 0 ? "+" : ""}${val.delta_pct}%)` : ""}`
                                : String(val)}
                            </span>
                          </div>
                        ))}
                        {Object.keys(treatments).length === 0 && <p className="text-gray-400">No treatment variables recorded.</p>}
                        {manifest?.experiment?.isolation_verified && (
                          <p className="pt-1 text-xs text-gray-400">Isolation verified: zero simultaneous changes elsewhere.</p>
                        )}
                      </div>
                    </div>
                    <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Multi-objective constraints</p>
                      <div className="mt-2 space-y-1.5 text-xs">
                        {constraints.length > 0 ? constraints.slice(0, 6).map((c: any, i: number) => (
                          <div key={i} className="flex items-baseline justify-between gap-2 border-b border-white/5 pb-1">
                            <span className="text-gray-300">{c.name}</span>
                            <span className="font-mono text-gray-200">{c.limit}</span>
                          </div>
                        )) : <p className="text-gray-400">No active constraints recorded.</p>}
                      </div>
                    </div>
                    <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Sealed holdout validation</p>
                      <div className="mt-2 space-y-1.5 text-xs">
                        {Array.isArray(validation.holdout_window) && (
                          <div className="flex items-baseline justify-between gap-2 border-b border-white/5 pb-1">
                            <span className="text-gray-300">Holdout window</span>
                            <span className="font-mono text-gray-200">t = [{validation.holdout_window[0]}, {validation.holdout_window[1]}] s</span>
                          </div>
                        )}
                        {validation.is_zero_leakage !== undefined && (
                          <div className="flex items-baseline justify-between gap-2 border-b border-white/5 pb-1">
                            <span className="text-gray-300">Zero data leakage</span>
                            <span className={`font-mono font-semibold ${validation.is_zero_leakage ? "text-[#C8F04B]" : "text-red-400"}`}>
                              {validation.is_zero_leakage ? "Verified disjoint" : "Unverified"}
                            </span>
                          </div>
                        )}
                        {typeof validation.holdout_r2 === "number" && (
                          <div className="flex items-baseline justify-between gap-2 border-b border-white/5 pb-1">
                            <span className="text-gray-300">Holdout R² / gate</span>
                            <span className="font-mono font-semibold text-gray-100">
                              {validation.holdout_r2.toFixed(3)}{validation.gate_verdict ? ` (${validation.gate_verdict})` : ""}
                            </span>
                          </div>
                        )}
                        {/* A gate that could not evaluate has no R² to show. It says so, in the
                            place the number would have been, rather than leaving the row out and
                            letting the reader assume nothing was measured. */}
                        {typeof validation.holdout_r2 !== "number" && validation.gate_verdict === "FAILED" && (
                          <div
                            data-testid="holdout-gate-refused"
                            className="flex flex-col gap-1 border-b border-white/5 pb-1"
                          >
                            <span className="text-gray-300">Holdout R² / gate</span>
                            <span className="font-mono text-xs text-amber-200">
                              Not computed ({String(validation.gate_verdict).toLowerCase()})
                              {validation.gate_refusal ? `: ${validation.gate_refusal}` : ": the gate could not evaluate"}
                            </span>
                          </div>
                        )}
                        {manifest?.benchmark?.label && (
                          <span data-testid="benchmark-label" className="mt-1 inline-block rounded border border-white/20 px-2 py-1 text-xs font-semibold text-white">{manifest.benchmark.label}</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </section>

            {/* Panel: parameter eligibility gate */}
            <section
              id="panel-setup-engineering.panel.gate"
              data-testid="setup-engineering-panel-gate"
              className={panelClassName(visibility, "setup-engineering.panel.gate")}
            >
              {populated && (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 size={14} className="text-[#C8F04B]" />
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Identifiable, eligible</p>
                    </div>
                    <ul className="mt-2 list-inside list-disc space-y-1 text-xs text-gray-300">
                      {eligible.length > 0 ? eligible.map((param, i) => {
                        const rec = gate.parameter_records?.[param]?.evidence;
                        return (
                          <li key={i}>
                            <span className="font-mono text-gray-100">{param}</span>
                            {rec && (
                              <span className="text-gray-400">
                                {rec.sensitivities !== undefined ? `, sens ${rec.sensitivities}` : ""}
                                {rec.cross_window_cv_pct !== undefined ? `, CV ${rec.cross_window_cv_pct}%` : ""}
                                {rec.std_error !== undefined ? `, SE ${rec.std_error}` : ""}
                              </span>
                            )}
                          </li>
                        );
                      }) : <li>No identifiable parameters in the manifest.</li>}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                    <div className="flex items-center gap-2">
                      <AlertTriangle size={14} className="text-gray-300" />
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Partially identifiable</p>
                    </div>
                    <ul className="mt-2 list-inside list-disc space-y-1 text-xs text-gray-300">
                      {needsUncertainty.length > 0 ? needsUncertainty.map((p, i) => (
                        <li key={i}><span className="font-mono text-gray-100">{p}</span>: permitted only with explicit variance bounds.</li>
                      )) : <li className="text-gray-400">Permitted only with explicit variance bounds or a regularizer penalty.</li>}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-red-500/30 bg-red-950/10 p-3">
                    <div className="flex items-center gap-2">
                      <XCircle size={14} className="text-red-400" />
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-red-300">Unidentifiable, prohibited</p>
                    </div>
                    <ul className="mt-2 list-inside list-disc space-y-1 text-xs text-gray-300">
                      {prohibited.length > 0 ? prohibited.map((p, i) => (
                        <li key={i}><span className="font-mono text-gray-100">{p}</span>: prohibited from optimization.</li>
                      )) : <li className="text-gray-400">None recorded in the manifest.</li>}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-red-500/30 bg-red-950/10 p-3">
                    <div className="flex items-center gap-2">
                      <Lock size={14} className="text-red-400" />
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-red-300">Numerically failed, prohibited</p>
                    </div>
                    <ul className="mt-2 list-inside list-disc space-y-1 text-xs text-gray-300">
                      {numericallyFailed.length > 0 ? numericallyFailed.map((p, i) => (
                        <li key={i}><span className="font-mono text-gray-100">{p}</span>: numerically failed, prohibited.</li>
                      )) : <li className="text-gray-400">None recorded in the manifest.</li>}
                    </ul>
                  </div>
                </div>
              )}
            </section>

            {/* Panel: prediction and reconciliation */}
            <section
              id="panel-setup-engineering.panel.recon"
              data-testid="setup-engineering-panel-recon"
              className={panelClassName(visibility, "setup-engineering.panel.recon")}
            >
              {populated && !manifest?.prediction && !manifest?.reconciliation && (
                <div data-testid="no-reconciliation" className="rounded-lg border border-white/10 bg-white/5 p-3 text-xs text-gray-300">
                  No track-test prediction or reconciliation exists for this run. Nobody approved it and no track test took place.
                </div>
              )}
              {populated && (manifest?.prediction || manifest?.reconciliation) && (
                <div className="space-y-3">
                  {manifest?.prediction && (
                  <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                    <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">
                      Sealed track-test prediction{prediction.prediction_id ? `, ${prediction.prediction_id}` : ""}
                    </p>
                    <p className="mt-1 text-xs text-gray-400">Sealed before the track session; tamper-evident hash.</p>
                    <div className="mt-2 grid grid-cols-1 gap-3 md:grid-cols-3">
                      {[
                        { key: "peak_roll_angle_deg", label: "Expected roll delta", unit: "°" },
                        { key: "peak_lateral_accel_g", label: "Expected lateral accel delta", unit: " G" },
                        { key: "front_susp_travel_mm", label: "Expected travel delta", unit: " mm" },
                      ].map(({ key, label, unit }) => (
                        expectedDelta[key] !== undefined ? (
                          <div key={key} className="rounded-lg border border-white/10 bg-white/5 p-3">
                            <p className="text-xs text-gray-400">{label}</p>
                            <p className="mt-1 font-mono text-base font-bold text-white">{expectedDelta[key]}{unit}</p>
                            {Array.isArray(uncertainty[key]) && (
                              <p className="text-xs text-gray-400">95% CI [{uncertainty[key][0]}, {uncertainty[key][1]}]{unit}</p>
                            )}
                          </div>
                        ) : null
                      ))}
                    </div>
                  </div>
                  )}

                  {manifest?.reconciliation && (
                  <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                    <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">
                      Post-track reconciliation{reconciliation.reconciliation_id ? `, ${reconciliation.reconciliation_id}` : ""}
                    </p>
                    {reconciliation.actual_session_id && (
                      <p className="mt-1 text-xs text-gray-400">Evaluated against session {reconciliation.actual_session_id}. The prediction was not altered retroactively.</p>
                    )}
                    <div className="mt-2 overflow-x-auto">
                      <table className="w-full text-left text-xs text-gray-300">
                        <thead className="border-b border-white/10 uppercase text-gray-500">
                          <tr>
                            <th className="py-2 px-2">Metric</th>
                            <th className="py-2 px-2">Predicted</th>
                            <th className="py-2 px-2">Measured</th>
                            <th className="py-2 px-2">Prediction error</th>
                            <th className="py-2 px-2">Direction</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-white/5">
                          {[
                            { key: "peak_roll_angle_deg", label: "Peak chassis roll", unit: "°" },
                            { key: "peak_lateral_accel_g", label: "Peak lateral accel", unit: " G" },
                            { key: "front_susp_travel_mm", label: "Front suspension travel", unit: " mm" },
                          ].map(({ key, label, unit }) => {
                            const pred = prediction.expected_candidate_metric?.[key];
                            const err = reconciliation.prediction_error?.[key];
                            if (pred === undefined && err === undefined) return null;
                            return (
                              <tr key={key}>
                                <td className="py-2 px-2 font-medium text-gray-100">{label}</td>
                                <td className="py-2 px-2 font-mono">{pred !== undefined ? `${pred}${unit}` : ""}</td>
                                <td className="py-2 px-2 font-mono">{pred !== undefined && err !== undefined ? `${(pred + err).toFixed(2)}${unit}` : ""}</td>
                                <td className="py-2 px-2 font-mono">{err !== undefined ? `+${err}${unit}` : ""}</td>
                                <td className={`py-2 px-2 font-mono font-semibold ${reconciliation.directional_agreement ? "text-[#C8F04B]" : "text-red-400"}`}>
                                  {reconciliation.directional_agreement ? "Match" : "Miss"}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                  )}
                </div>
              )}
            </section>

            {/* Panel: failure diagnostics */}
            <section
              id="panel-setup-engineering.panel.failures"
              data-testid="setup-engineering-panel-failures"
              className={panelClassName(visibility, "setup-engineering.panel.failures")}
            >
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Failure-mode diagnostics, 14 modes</p>
                <p className="mt-1 text-xs text-gray-400">Select a failure condition for the standardized five-section diagnostic.</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {FAILURE_MODES.map((mode) => (
                    <button
                      key={mode}
                      onClick={() => handleDiagnose(mode)}
                      className={`rounded-lg border px-2.5 py-1 text-xs transition ${
                        selectedFailure === mode
                          ? "border-[#C8F04B]/40 bg-[#C8F04B]/10 text-[#C8F04B]"
                          : "border-white/10 bg-white/5 text-gray-400 hover:text-white"
                      }`}
                    >
                      {mode.replace(/_/g, " ")}
                    </button>
                  ))}
                </div>
                {diagnoseError && (
                  <p role="alert" className="mt-4 text-xs text-red-300">{diagnoseError}</p>
                )}
                {failureDiagnostic && (
                  <div className="mt-4 space-y-3 rounded-lg border border-white/10 bg-white/5 p-4 text-xs">
                    <p className="rounded border border-white/10 bg-white/5 px-2 py-1 text-xs italic text-gray-400" data-testid="setup-engineering-diagnostic-reference">
                      Reference: what this failure mode means. Not a result from your run.
                    </p>
                    {[
                      { key: "WHAT_FAILED", label: "What fails in this mode", cls: "text-gray-100" },
                      { key: "WHY", label: "Why it happens", cls: "text-gray-300" },
                      { key: "WHAT_CANNOT_BE_CLAIMED", label: "What cannot be claimed", cls: "text-red-300" },
                      { key: "WHAT_CAN_BE_DONE_NEXT", label: "What can be done next", cls: "text-gray-100" },
                    ].map(({ key, label, cls }) => (
                      failureDiagnostic[key] ? (
                        <div key={key}>
                          <p className="font-bold uppercase tracking-[0.14em] text-zinc-300">{label}</p>
                          <p className={`mt-0.5 leading-relaxed ${cls}`}>{failureDiagnostic[key]}</p>
                        </div>
                      ) : null
                    ))}
                  </div>
                )}
              </div>
            </section>

            <PanelChips
              panels={SETUP_ENG_PANELS}
              activeId={activePanel}
              pinned={layers.pinned}
              onShow={showPanel}
              onPin={layers.pin}
              variant="in-card"
            />
          </div>
        </StudioCard>
      </div>
    </StudioShell>
  );
}
