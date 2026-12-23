"use client";

import { describeTrackLike } from "../../lib/runLabels";
import { useState, useRef, useEffect, Suspense } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  FileText, Download, Share2, CheckCircle2, ShieldCheck,
  TrendingDown, Activity, Layers, AlertCircle, ArrowUpRight,
  Printer, Copy, Check, Car, Sparkles, Gauge, ChevronRight,
  FileDown, Eye, Loader2, RefreshCw, XCircle, ShieldAlert
} from "lucide-react";
import Plot from "../../components/sim/Plot";
import PDFExport from "../../components/PDFExport";
import { ReportsApi, SimulationApi } from "../../lib/api_client";
import { classifyReportLoadError } from "../../lib/reportLoadError";
import { createRunLoadGuard } from "../../lib/reportLoadOnce";
import { reportedInputLineage } from "../../lib/reportProvenance";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { alertModal } from "../../components/sim/ModalHost";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { REPORT_PANELS as PANELS, REPORT_INVENTORY as INVENTORY } from "./inventory";

const DARK_PLOT_BASE = {
  paper_bgcolor: "transparent",
  plot_bgcolor: "transparent",
  font: { color: "#94A3B8", size: 10, family: "Inter, monospace" },
  xaxis: { color: "#94A3B8", gridcolor: "#161618", zerolinecolor: "#2a2a2a", tickfont: { color: "#94A3B8" } },
  yaxis: { color: "#94A3B8", gridcolor: "#161618", zerolinecolor: "#2a2a2a", tickfont: { color: "#94A3B8" } },
  margin: { l: 45, r: 15, t: 25, b: 35 },
  autosize: true,
};

function ReportContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { simulation, setSimulation } = useWorkspace();

  const queryRunId =
    searchParams.get("run_id") ||
    searchParams.get("simulation_run_id") ||
    searchParams.get("id") ||
    simulation.activeRunId ||
    "";

  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(true);
  // SL-18: bounded hydration. After 12 s we stop implying the report is about
  // to arrive and offer an explicit retry instead of an endless spinner.
  const [loadTimedOut, setLoadTimedOut] = useState(false);
  useEffect(() => {
    if (!loading) {
      setLoadTimedOut(false);
      return;
    }
    const timer = setTimeout(() => setLoadTimedOut(true), 12000);
    return () => clearTimeout(timer);
  }, [loading]);
  const [error, setError] = useState<string | null>(null);

  const [runsList, setRunsList] = useState<any[]>([]);
  const [selectedRunLabel, setSelectedRunLabel] = useState<string>(queryRunId || "");
  const [baselineRunLabel, setBaselineRunLabel] = useState<string>("");

  const [report, setReport] = useState<any>(null);
  const [approvalModalOpen, setApprovalModalOpen] = useState(false);
  const [approvalAction, setApprovalAction] = useState<"APPROVED" | "REJECTED">("APPROVED");
  const [approvalComment, setApprovalComment] = useState("");
  const [submittingApproval, setSubmittingApproval] = useState(false);

  const [shareModalOpen, setShareModalOpen] = useState(false);
  const [shareUrl, setShareUrl] = useState<string>("");
  const [shareProvenance, setShareProvenance] = useState<string>("");
  const [shareMessage, setShareMessage] = useState<string>("");
  const [sharing, setSharing] = useState(false);

  const reportRef = useRef<HTMLDivElement>(null);
  const benchmarkFallbackAttemptedRef = useRef<boolean>(false);
  // One create_from_run POST per run per visit; see lib/reportLoadOnce.ts.
  const runLoadGuard = useRef(createRunLoadGuard());

  useEffect(() => {
    // loadReportForRun writes the active run into the workspace context, which
    // changes queryRunId and runs this effect again. Without this check that second
    // pass posts create_from_run a second time for the run that was just created.
    if (queryRunId && runLoadGuard.current.hasRun(queryRunId)) {
      setLoading(false);
      return;
    }
    async function init() {
      benchmarkFallbackAttemptedRef.current = false;
      setLoading(true);
      setError(null);
      try {
        let activeRun = queryRunId;
        const runsRes = await ReportsApi.listRuns(20).catch((e: any) => {
          // A signed-out or plan error must reach the access state, not be read as "no runs".
          if (classifyReportLoadError(e?.message) !== "other") throw e;
          return { total: 0, runs: [] };
        });
        setRunsList(runsRes.runs || []);

        if (!activeRun && runsRes.runs && runsRes.runs.length > 0) {
          activeRun = runsRes.runs[0].label;
          setSelectedRunLabel(activeRun || "");
        }

        if (activeRun) {
          await loadReportForRun(activeRun);
        } else {
          await triggerBenchmarkSimulation();
        }
      } catch (err: any) {
        console.error("Report initialization failed:", err);
        setError(err.message || "Failed to load engineering report.");
      } finally {
        setLoading(false);
      }
    }
    init();
  }, [queryRunId]);

  async function loadReportForRun(runIdOrLabel: string, allowFallback: boolean = true, baselineId?: string) {
    setLoading(true);
    setError(null);
    const activeBaseline = baselineId !== undefined ? baselineId : baselineRunLabel;
    try {
      const recordRes = await ReportsApi.createReportFromRun({
        simulation_run_id: runIdOrLabel,
        baseline_run_id: activeBaseline || undefined,
        title: `Engineering Decision & Compliance Report — ${runIdOrLabel}`,
      }).catch(async () => {
        const hyd = await ReportsApi.hydrateReport(runIdOrLabel, activeBaseline || undefined);
        return { id: hyd.simulation_run_id, token: "", status: "PROPOSED", doc_id: hyd.doc_id, hydrated: hyd };
      });

      const hydratedData = recordRes.hydrated;
      setReport({
        ...hydratedData,
        recordId: recordRes.id,
        token: recordRes.token,
        status: recordRes.status || "PROPOSED",
        shareUrl: recordRes.share_url || `/report/${recordRes.token}`,
      });
      setSelectedRunLabel(runIdOrLabel);
      setSimulation({ activeRunId: runIdOrLabel });
      runLoadGuard.current.mark(runIdOrLabel, activeBaseline || "");

      if (recordRes.token) {
        const fullRecord = await ReportsApi.getReportRecord(recordRes.token).catch(() => null);
        if (fullRecord) {
          setReport((prev: any) => ({
            ...prev,
            ...fullRecord,
            status: fullRecord.status,
            approval: {
              status: fullRecord.status,
              name: fullRecord.approved_by_email ? fullRecord.approved_by_email.split("@")[0].toUpperCase() : undefined,
              role: fullRecord.approved_by_role || undefined,
              timestamp: fullRecord.approved_at || undefined,
              comment: fullRecord.approval_comment || undefined,
              signature: fullRecord.approval_signature,
            },
            signature_verification: fullRecord.signature_verification,
          }));
        }
      }
    } catch (err: any) {
      console.warn("Failed to load run report:", err);
      if (allowFallback && !benchmarkFallbackAttemptedRef.current && runIdOrLabel !== "latest") {
        try {
          await triggerBenchmarkSimulation();
          return;
        } catch (fallbackErr: any) {
          setError(fallbackErr.message || `Failed to hydrate report for ${runIdOrLabel}`);
          return;
        }
      }
      setError(err?.message || `Failed to hydrate report for ${runIdOrLabel}`);
    } finally {
      setLoading(false);
    }
  }

  async function triggerBenchmarkSimulation() {
    if (benchmarkFallbackAttemptedRef.current) {
      setError("Failed to hydrate latest benchmark report.");
      setLoading(false);
      return;
    }
    benchmarkFallbackAttemptedRef.current = true;
    setLoading(true);
    setError(null);
    try {
      await loadReportForRun("latest", false);
    } catch (err: any) {
      console.error("Benchmark run failed:", err);
      setError("Failed to execute benchmark simulation. " + (err.message || ""));
    } finally {
      setLoading(false);
    }
  }

  const handleShareClick = async () => {
    if (!report) return;
    setSharing(true);
    try {
      const targetId = report.token || report.recordId || report.simulation_run_id;
      const shareRes = await ReportsApi.shareReportToken(targetId);
      const fullUrl = `${window.location.origin}/report/${shareRes.token}`;
      setShareUrl(fullUrl);
      setShareProvenance(typeof shareRes.provenance === "string" ? shareRes.provenance : "");
      setShareMessage(typeof shareRes.message === "string" ? shareRes.message : "");
      if (typeof navigator !== "undefined") {
        await navigator.clipboard.writeText(fullUrl);
        setCopied(true);
        setTimeout(() => setCopied(false), 3000);
      }
      setShareModalOpen(true);
    } catch (err) {
      console.error("Failed to share report:", err);
      void alertModal("Failed to generate share token. Ensure report is persisted.");
    } finally {
      setSharing(false);
    }
  };

  const handleOpenApprovalModal = (action: "APPROVED" | "REJECTED") => {
    setApprovalAction(action);
    setApprovalComment("");
    setApprovalModalOpen(true);
  };

  const handleConfirmApproval = async () => {
    if (!report) return;
    setSubmittingApproval(true);
    try {
      const targetId = report.token || report.recordId || report.simulation_run_id;
      const res = await ReportsApi.updateReportStatus(targetId, approvalAction, approvalComment);

      setReport((prev: any) => ({
        ...prev,
        status: res.status,
        approval: {
          status: res.status,
          name: res.approved_by_email ? res.approved_by_email.split("@")[0].toUpperCase() : undefined,
          role: res.approved_by_role || undefined,
          timestamp: res.approved_at,
          comment: res.approval_comment,
          signature: res.approval_signature,
        },
        signature_verification: {
          signed: true,
          signature_valid: true,
          tamper_detected: false,
        },
      }));
      setApprovalModalOpen(false);
    } catch (err: any) {
      void alertModal(`Approval operation failed: ${err.message || "Unauthorized"}`);
    } finally {
      setSubmittingApproval(false);
    }
  };

  const layers = useStudioLayers("report");
  const deck = usePanelDeck(layers, PANELS);

  if (loading) {
    // SL-18: section skeletons that match the real report layout, so the page
    // keeps its shape while it hydrates instead of blocking on a spinner.
    const SkeletonBlock = ({ h = "h-4", w = "w-full" }: { h?: string; w?: string }) => (
      <div className={`${h} ${w} rounded bg-white/[0.06] animate-pulse`} />
    );
    return (
      <div className="min-h-[calc(100vh-44px)] bg-[#08080a] text-white p-6 sm:p-8">
        <div className="max-w-6xl mx-auto space-y-6" role="status" aria-live="polite" aria-busy="true">
          <div className="flex items-center justify-between gap-4">
            <div className="space-y-2">
              <SkeletonBlock h="h-3" w="w-40" />
              <SkeletonBlock h="h-7" w="w-72" />
            </div>
            <div className="flex gap-2">
              <SkeletonBlock h="h-9" w="w-28" />
              <SkeletonBlock h="h-9" w="w-28" />
            </div>
          </div>
          <span className="sr-only">Hydrating engineering report</span>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 space-y-3">
                <SkeletonBlock h="h-3" w="w-24" />
                <SkeletonBlock h="h-6" w="w-20" />
              </div>
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {[0, 1, 2].map((i) => (
              <div key={i} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 space-y-3">
                <SkeletonBlock h="h-3" w="w-32" />
                <SkeletonBlock h="h-40" w="w-full" />
                <SkeletonBlock h="h-3" w="w-3/4" />
              </div>
            ))}
          </div>
          {loadTimedOut && (
            <div className="rounded-xl border border-signal bg-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <p className="text-xs text-gray-100 leading-relaxed">
                The report is taking longer than 12 s to hydrate. Nothing was lost — reload to retry the same run.
              </p>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="px-3 py-2 rounded-lg bg-signal text-carbon text-xs font-bold hover:brightness-110 transition-colors flex items-center gap-2"
              >
                <RefreshCw size={13} /> Retry
              </button>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (error || !report) {
    const errKind = classifyReportLoadError(error);
    if (errKind === "signed_out" || errKind === "plan") {
      return (
        <div className="min-h-[calc(100vh-44px)] bg-[#08080a] text-white flex flex-col items-center justify-center p-8 space-y-4" data-testid="report-access-state">
          <AlertCircle className="text-gray-400" size={36} />
          <h1 className="text-lg font-bold text-white">{errKind === "signed_out" ? "Sign in again to open this report" : "Reports need a Pro plan"}</h1>
          <p className="text-xs text-gray-400 max-w-md text-center">
            {errKind === "signed_out"
              ? "Your session has expired or is no longer valid. Nothing was lost. Sign in and the report will load."
              : "Your plan does not include decision reports."}
          </p>
          <Link
            href={errKind === "signed_out" ? "/auth/login?redirect=/report" : "/pricing"}
            className="px-4 py-2 bg-signal text-carbon border border-signal text-xs font-bold rounded-xl hover:brightness-110 transition-colors"
          >
            {errKind === "signed_out" ? "Sign in" : "See plans"}
          </Link>
        </div>
      );
    }
    return (
      <div className="min-h-[calc(100vh-44px)] bg-[#08080a] text-white flex flex-col items-center justify-center p-8 space-y-4">
        <AlertCircle className="text-red-400" size={36} />
        <h1 className="text-lg font-bold text-red-300">Report Loading Error</h1>
        <p className="text-xs text-gray-400 max-w-md text-center">{error || "No engineering report data found."}</p>
        <button
          onClick={triggerBenchmarkSimulation}
          className="px-4 py-2 bg-signal text-carbon border border-signal text-xs font-bold rounded-xl hover:brightness-110 transition-colors flex items-center gap-2"
        >
          <RefreshCw size={14} /> Execute Real Benchmark Simulation
        </button>
      </div>
    );
  }

  const p = report.params || {};
  const r = report.result || {};
  // The acceleration is labelled by the filter that was actually applied. The backend only
  // emits "Wk-Weighted RMS Accel" when the solver produced a Wk-weighted value, and puts an
  // unweighted run under "Unweighted RMS Accel". Stored reports from before that change carry
  // no comfort_weighting, so they keep the old test: a positive rms_body_accel_wk.
  const comfortWeighted =
    report.comfort_weighting != null
      ? report.comfort_weighting === "Wk"
      : typeof r.rms_body_accel_wk === "number" && r.rms_body_accel_wk > 0;
  const comfortValid =
    comfortWeighted && typeof r.rms_body_accel_wk === "number" && r.rms_body_accel_wk > 0;
  const metrics: Record<string, any> = { ...(report.metrics || {}) };
  const rmsAccelKey = comfortValid ? "Wk-Weighted RMS Accel" : "Unweighted RMS Accel";
  const rmsAccel = metrics[rmsAccelKey];
  if (!comfortValid) delete metrics["Wk-Weighted RMS Accel"];
  const comfortCategory: string | undefined = comfortValid ? report.comfort_category : undefined;
  const hasSeries = Array.isArray(report.plot_data?.time) && report.plot_data.time.length > 1 && Array.isArray(report.plot_data?.z_s) && report.plot_data.z_s.length > 1;
  const plotData = report.plot_data || {};
  const isApproved = report.status === "APPROVED" || report.status === "EXPORTED";
  const isRejected = report.status === "REJECTED";

  const hasText = (v: unknown) => typeof v === "string" && v.trim() !== "" && !/^baseline run \(no comparison\)$/i.test(v.trim());
  const kpi = (id: string, label: string, v: unknown): CockpitNumber | null => (hasText(v) ? { id, label, value: String(v), tone: "plain" } : null);
  const numbers = [
    kpi("report.number.lap", "Simulated lap delta", metrics["Simulated Lap Delta"]),
    kpi("report.number.grip", "Front turn-in grip", metrics["Front Turn-in Grip"]),
    kpi("report.number.stability", "Rear platform stability", metrics["Rear Platform Stability"]),
    typeof report.correlation_pct === "number" ? { id: "report.number.correlation", label: "Telemetry correlation", value: report.correlation_pct.toFixed(1), unit: "%" } : null,
    kpi("report.number.freq", "Heave natural frequency", metrics["Heave Natural Frequency"]),
    kpi("report.number.zeta", "Damping ratio", metrics["Damping Ratio"]),
  ].filter((n): n is CockpitNumber => n !== null);
  const col = ([
    ["Sprung mass (kg)", p.m_s],
    ["Spring rate (N/m)", p.k_s],
    ["Damping (Ns/m)", p.c],
    ["Tire stiffness (N/m)", p.k_t],
    [rmsAccelKey, rmsAccel],
    ["Vibration dose value", metrics["Vibration Dose Value (VDV)"]],
    ["Comfort category", comfortCategory],
  ] as [string, unknown][]).filter(([, v]) => v !== null && v !== undefined && String(v).trim() !== "").map(([label, v]) => ({ label, value: String(v) }));
  const refs: [string, string][] = [["Vehicle", hasText(report.vehicle_ref) ? String(report.vehicle_ref) : "NOT SET"], ["Track", hasText(report.track_ref) ? String(report.track_ref) : "NOT SET"], ["Setup", hasText(report.setup_ref) ? String(report.setup_ref) : "NOT SET"], ...(hasText(report.run_id) ? [["Run", String(report.run_id)] as [string, string]] : [])];
  const btn = "inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal";
  const sel = "rounded border border-hairline bg-carbon px-2 py-1 font-mono text-xs text-gray-200 focus:border-signal focus:outline-none";

  return (
    <StudioShell
      pageId="report"
      title={report.title || "Engineering Decision and Compliance Report"}
      subtitle={[hasText(report.doc_id) ? report.doc_id : "NOT SET", ...refs.map(([k, v]) => `${k}: ${v}`)].filter(Boolean).join(" · ")}
      status={{ label: String(report.status), tone: isApproved ? "ok" : isRejected ? "bad" : "idle" }}
      numbers={numbers}
      primaryAction={isApproved ? undefined : { label: "Sign and approve", onClick: () => handleOpenApprovalModal("APPROVED") }}
      secondaryActions={
        <>
          {runsList.length > 1 && (
            <select aria-label="Select simulation run" value={selectedRunLabel}
              onChange={(e) => { const nextRun = e.target.value; setSelectedRunLabel(nextRun); if (baselineRunLabel === nextRun) { setBaselineRunLabel(""); loadReportForRun(nextRun, true, ""); } else { loadReportForRun(nextRun); } }}
              className={sel}>
              {runsList.map((run) => <option key={run.label} value={run.label}>{run.label} ({run.track_ref || run.simulation_type})</option>)}
            </select>
          )}
          {runsList.length > 1 && (
            <select aria-label="Compare against baseline run" value={baselineRunLabel}
              onChange={(e) => { const nextBase = e.target.value; setBaselineRunLabel(nextBase); loadReportForRun(selectedRunLabel || report.run_id, true, nextBase); }}
              className={sel}>
              <option value="">Baseline run (no comparison)</option>
              {runsList.filter((run) => run.label !== selectedRunLabel).map((run) => <option key={run.label} value={run.label}>vs {run.label}</option>)}
            </select>
          )}
          {!isRejected && !isApproved && (
            <button onClick={() => handleOpenApprovalModal("REJECTED")} className={btn}><XCircle size={12} /> Reject</button>
          )}
          <PDFExport
            runLabel={report.run_id}
            fileName={`SuspensionLab-PRO-Decision-Report-${report.run_id}`}
            title="Engineering Decision & Compliance Report"
            docId={report.doc_id}
            vehicleRef={report.vehicle_ref}
            setupRef={report.setup_ref}
            trackRef={report.track_ref}
            tireRef={report.tire_ref}
            telemetryRef={report.telemetry_ref}
            solverVersion={report.solver_version}
            physicsVersion={report.physics_version}
            softwareBuild={report.software_build}
            inputHash={report.input_hash}
            resultHash={report.result_hash}
            artifactHash={report.artifact_hash}
            validationStatus={report.validation_status}
            correlationPct={report.correlation_pct}
            comfortCategory={comfortCategory}
            metrics={metrics}
            paramChanges={report.param_changes}
            plotData={plotData}
            approval={report.approval || { status: report.status, signature: report.approval_signature }}
          />
          <button onClick={handleShareClick} disabled={sharing} className={btn}>
            {sharing ? <Loader2 size={12} className="animate-spin text-signal" /> : copied ? <Check size={12} className="text-signal" /> : <Share2 size={12} />}
            {copied ? "Link copied" : "Share token"}
          </button>
          <Link href="/garage" className={btn}>Garage <ArrowUpRight size={12} /></Link>
        </>
      }
      leftCards={
        <>
          <VerdictRail
            status={hasText(report.validation_status) ? (String(report.validation_status).toUpperCase() === "UNVALIDATED" ? "WARNING" : report.validation_status) : "NOT_RUN"}
            statusLabel={hasText(report.validation_status) ? String(report.validation_status) : "No validation recorded"}
            statusDetail={`Approval status: ${report.status}`}
            heroes={typeof report.correlation_pct === "number" ? [{ label: "Telemetry correlation", value: report.correlation_pct.toFixed(1), unit: "%" }] : []}
          >
            <p className="text-xs text-gray-400">Approval: {String(report.status)}</p>
          </VerdictRail>
          {(report as any).is_default_vehicle_baseline && (
            <StudioCard title="Reference baseline" testId="report-baseline-note">
              <p className="text-xs text-gray-100">Reference baseline on the default vehicle, not your car. Run a simulation on your own parameters first.</p>
            </StudioCard>
          )}
        </>
      }
      numbersColumn={col.length ? { rows: col, title: "Run parameters and ride" } : undefined}
      footer={report.software_build && report.software_build !== "UNSET" ? { build: report.software_build } : undefined}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div ref={reportRef}>
        <PanelDeck
          layers={layers}
          deck={deck}
          panels={[
          { item: PANELS[0], body: (
          <div className="print-card space-y-6">
            <h2 className="text-lg font-bold text-white print:text-black border-b border-[#1c1c20] print:border-gray-300 pb-2 flex items-center gap-2">
              <Sparkles size={16} className="text-signal print:text-black" />
              1. Executive Decision Summary & Performance Metrics
            </h2>

            {/* Decision Narrative & Dynamic Chart */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 space-y-4">
                <h3 className="text-sm font-bold text-white print:text-black flex items-center gap-2">
                  Run summary and simulated transient
                </h3>
                <div className="space-y-2 text-xs text-gray-300 print:text-gray-800 leading-relaxed font-mono bg-black/40 print:bg-gray-50 p-4 rounded-xl border border-[#1b1b20] print:border-gray-200">
                  {r.zeta_s != null && (
                    <p><strong className="text-gray-100 print:text-black">Damping ratio</strong> ζ_s = {Number(r.zeta_s).toFixed(2)}</p>
                  )}
                  {(p.k_s != null || p.c != null) && (
                    <p><strong className="text-gray-100 print:text-black">Configured</strong> {p.k_s != null ? `suspension stiffness ${p.k_s} N/m` : ""}{p.k_s != null && p.c != null ? " and " : ""}{p.c != null ? `damping ${p.c} Ns/m` : ""}</p>
                  )}
                  {rmsAccel && (
                    <p><strong className="text-signal print:text-black">{rmsAccelKey}</strong> {rmsAccel}</p>
                  )}
                </div>

                <div className="h-[220px]">
                  {hasSeries ? (
                    <Plot
                      data={[
                        {
                          x: plotData.time,
                          y: (plotData.z_s || []).map((v: number) => v * 1000),
                          name: "Body Displacement (z_s) [mm]",
                          type: "scatter", mode: "lines",
                          line: { color: "#C8F04B", width: 2 }
                        },
                        {
                          x: plotData.time,
                          y: (plotData.z_u || []).map((v: number) => v * 1000),
                          name: "Wheel Displacement (z_u) [mm]",
                          type: "scatter", mode: "lines",
                          line: { color: "#9CA3AF", width: 1.5, dash: "dot" }
                        }
                      ]}
                      layout={{
                        ...DARK_PLOT_BASE,
                        title: { text: "Simulated Time-Domain Transient (Distance/Time vs Displacement)", font: { color: "#94A3B8", size: 11 } },
                        legend: { orientation: "h", y: 1.15, font: { color: "#888", size: 9 } }
                      } as any}
                      config={{ displayModeBar: false, responsive: true }}
                      style={{ width: "100%", height: "100%" }}
                      useResizeHandler
                    />
                  ) : (
                    <div className="h-full flex items-center justify-center text-xs text-zinc-400 font-mono">
                      The solver returned no time series for this run, so there is no transient to plot.
                    </div>
                  )}
                </div>
              </div>

              {/* Setup Parameter Delta Card */}
              <div className="bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 space-y-4 flex flex-col justify-between">
                <div>
                  <h3 className="text-sm font-bold text-white print:text-black mb-3">Setup Parameter Changes</h3>
                  <div className="space-y-2.5">
                    {report.param_changes && report.param_changes.length > 0 ? (
                      report.param_changes.map((item: any, idx: number) => (
                      <div key={idx} className="flex items-center justify-between text-xs p-2 rounded-lg bg-black/30 print:bg-gray-100 border border-[#1a1a20] print:border-gray-200">
                        <div>
                          <p className="font-semibold text-gray-200 print:text-black">{item.parameter}</p>
                          <p className="text-xs text-zinc-400 print:text-gray-600">{item.baseline} &rarr; {item.simulated}</p>
                        </div>
                        <span className="font-mono text-signal print:text-black font-bold">{item.delta}</span>
                      </div>
                      ))
                    ) : (
                      <p className="text-xs text-zinc-400 print:text-gray-600 font-sans leading-relaxed">
                        No baseline comparison run for this report.
                        Run a baseline simulation first to compute real deltas.
                      </p>
                    )}
                  </div>
                </div>

                <div className="pt-4 border-t border-[#1a1a20] print:border-gray-200">
                  <p className="text-xs text-zinc-400 print:text-gray-600 font-sans leading-relaxed">
                    SHA-256 Input Lineage Fingerprint:<br />
                    <span className="text-gray-400 print:text-black break-all">{report.input_hash}</span>
                  </p>
                </div>
              </div>
            </div>
          </div>
          ) },
          { item: PANELS[1], body: (
          <div className="print-card space-y-4">
            <h2 className="text-lg font-bold text-white print:text-black border-b border-[#1c1c20] print:border-gray-300 pb-2 flex items-center gap-2">
              <Gauge size={16} className="text-signal print:text-black" />
              2. Lap Performance, G-G Envelope & Aerodynamics (Calculated Physics)
            </h2>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 space-y-4">
                <h3 className="text-sm font-bold text-white print:text-black">G-G Friction Bowl & Driver Exploitation</h3>
                <div className={(plotData?.gg_envelope) ? "h-[280px]" : ""}>
                  {plotData?.gg_envelope ? (
                    <Plot
                      data={[
                        {
                          x: plotData.gg_envelope.boundary_lat_g,
                          y: plotData.gg_envelope.boundary_long_g,
                          type: "scatter", mode: "lines", name: "Tire Limit",
                          line: { color: "#C8F04B", width: 1.5, dash: "dot" }
                        },
                        {
                          x: plotData.gg_envelope.sim_lat_g,
                          y: plotData.gg_envelope.sim_long_g,
                          type: "scatter", mode: "markers", name: "Simulated Points",
                          marker: { color: "#9CA3AF", size: 6, opacity: 0.8 }
                        }
                      ]}
                      layout={{
                        ...DARK_PLOT_BASE,
                        title: { text: "Lateral G vs Longitudinal G", font: { color: "#94A3B8", size: 11 } },
                        xaxis: { ...DARK_PLOT_BASE.xaxis, title: { text: "Lateral G", font: { color: "#94A3B8" } } },
                        yaxis: { ...DARK_PLOT_BASE.yaxis, title: { text: "Longitudinal G", font: { color: "#94A3B8" } } },
                      } as any}
                      config={{ displayModeBar: false, responsive: true }}
                      style={{ width: "100%", height: "100%" }}
                      useResizeHandler
                    />
                  ) : (
                    <p data-testid="report-plot-empty" className="text-xs text-gray-400">The solver returned no G-G envelope for this run.</p>
                  )}
                </div>
              </div>

              <div className="bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 space-y-4">
                <h3 className="text-sm font-bold text-white print:text-black">Aerodynamic Downforce vs Speed</h3>
                <div className={(Array.isArray(plotData?.aerodynamics?.speed_kmh) && plotData.aerodynamics.speed_kmh.length > 0) ? "h-[280px]" : ""}>
                  {Array.isArray(plotData?.aerodynamics?.speed_kmh) && plotData.aerodynamics.speed_kmh.length > 0 ? (
                    <Plot
                      data={[
                        {
                          x: plotData.aerodynamics.speed_kmh,
                          y: plotData.aerodynamics.downforce_n,
                          name: "Total Downforce [N]",
                          type: "scatter", mode: "lines",
                          line: { color: "#C8F04B", width: 2 }
                        },
                        {
                          x: plotData.aerodynamics.speed_kmh,
                          y: plotData.aerodynamics.drag_n,
                          name: "Aero Drag [N]",
                          type: "scatter", mode: "lines",
                          line: { color: "#9CA3AF", width: 1.5, dash: "dot" }
                        }
                      ]}
                      layout={{
                        ...DARK_PLOT_BASE,
                        title: { text: "Aero Forces F = 0.5 * rho * A * C * v^2", font: { color: "#94A3B8", size: 11 } },
                        xaxis: { ...DARK_PLOT_BASE.xaxis, title: { text: "Speed [km/h]", font: { color: "#94A3B8" } } },
                        yaxis: { ...DARK_PLOT_BASE.yaxis, title: { text: "Force [N]", font: { color: "#94A3B8" } } },
                      } as any}
                      config={{ displayModeBar: false, responsive: true }}
                      style={{ width: "100%", height: "100%" }}
                      useResizeHandler
                    />
                  ) : (
                    <p data-testid="report-plot-empty" className="text-xs text-gray-400">The solver returned no aerodynamic downforce or drag curves for this run.</p>
                  )}
                </div>
              </div>
            </div>
          </div>
          ) },
          { item: PANELS[2], body: (
          <div className="print-card space-y-4">
            <h2 className="text-lg font-bold text-white print:text-black border-b border-[#1c1c20] print:border-gray-300 pb-2 flex items-center gap-2">
              <Layers size={16} className="text-signal print:text-black" />
              3. Suspension Kinematics & Geometry Sign-Off (Double-Wishbone)
            </h2>

            <div className="bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 space-y-4">
              <h3 className="text-sm font-bold text-white print:text-black">Kinematic Camber & Toe Gain Curves</h3>
              <div className={(Array.isArray(plotData?.kinematics?.heave_travel_mm) && plotData.kinematics.heave_travel_mm.length > 0) ? "h-[280px]" : ""}>
                {Array.isArray(plotData?.kinematics?.heave_travel_mm) && plotData.kinematics.heave_travel_mm.length > 0 ? (
                  <Plot
                    data={[
                      {
                        x: plotData.kinematics.heave_travel_mm,
                        y: plotData.kinematics.camber_deg,
                        name: "Camber [deg]",
                        type: "scatter", mode: "lines+markers",
                        line: { color: "#9CA3AF", width: 2 }
                      },
                      {
                        x: plotData.kinematics.heave_travel_mm,
                        y: plotData.kinematics.toe_deg,
                        name: "Toe [deg] (Bump Steer)",
                        type: "scatter", mode: "lines+markers",
                        line: { color: "#9CA3AF", width: 1.5, dash: "dot" }
                      }
                    ]}
                    layout={{
                      ...DARK_PLOT_BASE,
                      title: { text: "Wheel Center Travel [mm] vs Angle [deg]", font: { color: "#94A3B8", size: 11 } },
                      xaxis: { ...DARK_PLOT_BASE.xaxis, title: { text: "Wheel Heave Travel [mm]", font: { color: "#94A3B8" } } },
                      yaxis: { ...DARK_PLOT_BASE.yaxis, title: { text: "Angle [deg]", font: { color: "#94A3B8" } } },
                    } as any}
                    config={{ displayModeBar: false, responsive: true }}
                    style={{ width: "100%", height: "100%" }}
                    useResizeHandler
                  />
                ) : (
                  <p data-testid="report-plot-empty" className="text-xs text-gray-400">The solver returned no camber or toe gain curve for this run.</p>
                )}
              </div>
            </div>
          </div>
          ) },
          { item: PANELS[3], body: (
          <div className="print-card space-y-4">
            <h2 className="text-lg font-bold text-white print:text-black border-b border-[#1c1c20] print:border-gray-300 pb-2 flex items-center gap-2">
              <Activity size={16} className="text-signal print:text-black" />
              4. ISO 2631-1 Ride Comfort & Vibration Exposure
            </h2>
            {!comfortValid && (
              <p className="text-xs text-gray-400">Ride comfort was not computed for this run: the solver returned no Wk-weighted body acceleration, so no ISO 2631 category is claimed{rmsAccel ? ", and the RMS shown below is unweighted" : ""}.</p>
            )}

            <div className="bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {hasText(rmsAccel) && <div className="p-4 bg-black/40 print:bg-gray-100 rounded-xl border border-[#1f1f26] print:border-gray-200">
                  <p className="text-xs text-zinc-400 print:text-gray-600 font-bold uppercase">{rmsAccelKey}</p>
                  <p className="text-xl font-bold font-sans leading-relaxed text-signal print:text-black mt-1">
                    {rmsAccel}
                  </p>
                  <p className="text-xs text-gray-400 print:text-gray-600 mt-0.5">
                    {comfortCategory ? `Category: ${comfortCategory}` : null}
                  </p>
                </div>}
                <div className="p-4 bg-black/40 print:bg-gray-100 rounded-xl border border-[#1f1f26] print:border-gray-200">
                  <p className="text-xs text-zinc-400 print:text-gray-600 font-bold uppercase">Vibration Dose Value (VDV)</p>
                  <p className="text-xl font-bold font-sans leading-relaxed text-gray-100 print:text-black mt-1">
                    {metrics["Vibration Dose Value (VDV)"]}
                  </p>
                  <p className="text-xs text-gray-400 print:text-gray-600 mt-0.5">
                    {(() => {
                      const v = parseFloat(String(metrics["Vibration Dose Value (VDV)"] || ""));
                      if (!Number.isFinite(v) || v <= 0) return "ISO 2631-1 Daily Check: Not evaluated";
                      return v <= 9.1 ? "ISO 2631-1 Daily Check: Below EAV (<= 9.1)" : v <= 17.0 ? "ISO 2631-1 Daily Check: Caution (9.1-17.0)" : "ISO 2631-1 Daily Check: Above ELV (> 17.0)";
                    })()}
                  </p>
                </div>
                <div className="p-4 bg-black/40 print:bg-gray-100 rounded-xl border border-[#1f1f26] print:border-gray-200">
                  <p className="text-xs text-zinc-400 print:text-gray-600 font-bold uppercase">Heave Natural Frequency</p>
                  <p className="text-xl font-bold font-sans leading-relaxed text-signal print:text-black mt-1">
                    {metrics["Heave Natural Frequency"]}
                  </p>
                  <p className="text-xs text-gray-400 print:text-gray-600 mt-0.5">
                    {metrics["Damping Ratio"] ? `Damping Ratio ζ = ${metrics["Damping Ratio"]}` : null}
                  </p>
                </div>
              </div>
            </div>
          </div>
          ) },
          { item: PANELS[4], body: (
          <div className="print-card space-y-4">
            <h2 className="text-lg font-bold text-white print:text-black border-b border-[#1c1c20] print:border-gray-300 pb-2 flex items-center gap-2">
              <ShieldCheck size={16} className="text-signal print:text-black" />
              5. Digital Twin Discrepancy & Merkle Audit Lineage
            </h2>

            <div className="bg-carbon border border-hairline print:bg-white print:border-gray-300 rounded p-6 font-mono text-xs text-gray-300 print:text-gray-800 space-y-2.5">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <p><strong className="text-zinc-400 print:text-gray-600">RUN_ID:</strong> {report.run_id}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">{describeTrackLike(report.track_ref).kind.toUpperCase().replace(" ", "_")}:</strong> {describeTrackLike(report.track_ref).value}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">DOC_ID:</strong> {report.doc_id}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">VALIDATION_STATUS:</strong> {report.validation_status}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">MODEL_VALIDITY_SCORE:</strong> {typeof report.correlation_pct === "number" ? `${report.correlation_pct.toFixed(1)}%` : "no telemetry dataset"}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">TELEMETRY_CORRELATION:</strong> {typeof report.correlation_pct === "number" ? `${report.correlation_pct.toFixed(1)}%` : "NO TELEMETRY DATASET"}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">SOLVER_LINEAGE:</strong> {report.solver_version}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">PHYSICS_VERSION:</strong> {report.physics_version}</p>
                <p><strong className="text-zinc-400 print:text-gray-600">SOFTWARE_BUILD:</strong> {report.software_build}</p>
                <p className="col-span-full"><strong className="text-zinc-400 print:text-gray-600">INPUT_HASH:</strong> <span className="break-all">{report.input_hash}</span></p>
                <p className="col-span-full"><strong className="text-zinc-400 print:text-gray-600">RESULT_HASH:</strong> <span className="break-all">{report.result_hash}</span></p>
                <p className="col-span-full"><strong className="text-zinc-400 print:text-gray-600">ARTIFACT_HASH:</strong> <span className="break-all text-signal">{report.artifact_hash}</span></p>
              </div>

              {/* Approval Box */}
              <div className={`mt-6 p-4 rounded-xl border ${
                isApproved
                  ? "bg-panel border-signal text-gray-100"
                  : isRejected
                  ? "bg-rose-950/30 border-rose-500/40 text-rose-300"
                  : "bg-panel border-hairline text-gray-100"
              }`}>
                <div className="flex items-center justify-between">
                  <span className="font-bold flex items-center gap-1.5">
                    <ShieldCheck size={16} /> CHIEF ENGINEER DECISION SIGN-OFF: {report.status}
                  </span>
                  <span className="text-xs uppercase font-bold tracking-widest px-2 py-0.5 rounded bg-black/40">
                    {report.approval?.role || "not recorded"}
                  </span>
                </div>
                {report.approval?.comment && (
                  <p className="mt-2 text-xs italic text-gray-300 font-sans">
                    &ldquo;{report.approval.comment}&rdquo;
                  </p>
                )}
                <div className="mt-3 text-xs text-gray-400 font-sans flex flex-wrap justify-between gap-2">
                  {report.approval?.name && <span>Signee: <strong>{report.approval.name}</strong></span>}
                  <span>Timestamp: <strong>{report.approval?.timestamp ? new Date(report.approval.timestamp).toUTCString() : "Pending"}</strong></span>
                </div>
                {report.approval?.signature && (
                  <div className="mt-2.5 pt-2 border-t border-white/10 text-xs font-mono break-all text-signal">
                    <strong>HMAC-SHA256 Signature:</strong> {report.approval.signature}
                  </div>
                )}
              </div>
            </div>
          </div>
          ) }
          ]}
        />
      </div>
      {/* ── APPROVAL MODAL ── */}
      {approvalModalOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#111114] border border-[#25252d] rounded-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <ShieldCheck size={18} className={approvalAction === "APPROVED" ? "text-signal" : "text-red-300"} />
              {approvalAction === "APPROVED" ? "Sign & Approve Engineering Report" : "Reject Engineering Report"}
            </h3>
            <p className="text-xs text-gray-400">
              {approvalAction === "APPROVED"
                ? "Your cryptographic HMAC signature will be permanently stamped on the canonical artifact hash. Only authorized Engineers or Leads can sign."
                : "Record rejection reason. The report will be marked REJECTED and preserved in immutable audit history."}
            </p>

            <div>
              <label className="text-xs font-semibold text-gray-400 mb-1 block">Decision Reason / Comments</label>
              <textarea
                value={approvalComment}
                onChange={(e) => setApprovalComment(e.target.value)}
                rows={3}
                className="w-full bg-[#18181e] border border-[#2c2c36] rounded-xl p-3 text-xs text-white placeholder-gray-500 focus:outline-none focus:border-signal font-mono"
                placeholder="Enter engineering rationale..."
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                onClick={() => setApprovalModalOpen(false)}
                disabled={submittingApproval}
                className="px-3.5 py-2 rounded-xl bg-[#1a1a20] hover:bg-[#22222a] text-xs font-semibold text-gray-400 hover:text-white transition"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmApproval}
                disabled={submittingApproval}
                className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 ${
                  approvalAction === "APPROVED" ? "bg-signal text-carbon hover:brightness-110" : "bg-red-500/80 hover:bg-red-500"
                }`}
              >
                {submittingApproval ? <Loader2 size={14} className="animate-spin" /> : <ShieldCheck size={14} />}
                Confirm {approvalAction === "APPROVED" ? "Approval" : "Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── SHARE TOKEN MODAL ── */}
      {shareModalOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-[#111114] border border-[#25252d] rounded-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <Share2 size={18} className="text-signal" />
              Backend Share Token Generated
            </h3>
            <p className="text-xs text-gray-400">
              {shareProvenance === "verified"
                ? "This report is hash-sealed: the engine provenance and the artifact are recorded, so the file is provably unchanged. A seal proves integrity, not validation. The link below grants public read access to the immutable simulation artifact:"
                : shareProvenance === "unverified_no_artifact"
                ? "This run was executed by the server, but no artifact hash is on record for it, so the link carries no seal. The contents are not client-supplied. The link below grants public read access to the report as it stands:"
                : shareProvenance === "unverified_legacy_params" ||
                  shareProvenance === "unverified_legacy_result" ||
                  shareProvenance === "unverified_legacy_payload"
                ? "This record predates the report hash covering its own payload, so part or all of it cannot be checked against the seal and the link carries none. Nothing here says the contents changed. The link below grants public read access to the report as it stands:"
                : shareProvenance === "server_executed_missing_references"
                ? "This run was executed by the server, so the contents are engine output. Some reference metadata is not set on the run (a tyre or telemetry reference, for example), so the report cannot be tied to a specific dataset. The link below grants public read access to the report as it stands:"
                : shareProvenance === "client-asserted"
                ? "This link shares content the client supplied, not engine output. It is labelled client-asserted and carries no engine seal. The link below grants public read access to the report as it stands:"
                : "The link below grants public read access to the report as it stands:"}
            </p>
            {shareMessage && shareProvenance !== "verified" && (
              <p className="text-xs text-gray-500">{shareMessage}</p>
            )}

            <div className="p-3 rounded-xl bg-black/50 border border-[#222] flex items-center justify-between gap-2">
              <span className="text-xs font-mono text-signal truncate">{shareUrl}</span>
              <button
                onClick={async () => {
                  await navigator.clipboard.writeText(shareUrl);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 2000);
                }}
                className="px-2.5 py-1 rounded-lg bg-[#222] hover:bg-[#333] text-xs text-white font-semibold shrink-0"
              >
                {copied ? "Copied" : "Copy"}
              </button>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                onClick={() => setShareModalOpen(false)}
                className="px-4 py-2 rounded-xl bg-[#1a1a20] hover:bg-[#22222a] text-xs font-semibold text-gray-300 hover:text-white transition"
              >
                Close
              </button>
              <Link
                href={shareUrl.replace(window.location.origin, "")}
                target="_blank"
                className="px-4 py-2 rounded-xl bg-signal text-carbon border border-signal text-xs font-bold hover:brightness-110 transition-colors flex items-center gap-1.5"
              >
                Open Shared View <ArrowUpRight size={14} />
              </Link>
            </div>
          </div>
        </div>
      )}

    </StudioShell>
  );
}

export default function ReportDashboardPage() {
  return (
    <Suspense fallback={
      <div className="min-h-[calc(100vh-44px)] bg-[#08080a] text-white flex items-center justify-center">
        <Loader2 className="animate-spin text-signal" size={32} />
      </div>
    }>
      <ReportContent />
    </Suspense>
  );
}
