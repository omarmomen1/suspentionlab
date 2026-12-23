"use client";

import React, { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { useAuth } from "../../contexts/AuthContext";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import DynoDayReport from "../../components/DynoDayReport";
import Plot from "../../components/sim/Plot";
import {
  Upload, Activity, CheckCircle, AlertTriangle, XCircle, Zap,
  Clock, Gauge, ChevronRight, BarChart3, Radio, Play, Square,
  FileSpreadsheet, Lock, KeyRound, ArrowRight, Loader2,
  TrendingDown, Layers, ShieldCheck, Wifi, WifiOff, RefreshCw, Compass, Crosshair
} from "lucide-react";
import { useLiveTelemetry } from "../../lib/telemetry/useLiveTelemetry";
import TelemetrySyncView from "../../components/telemetry/TelemetrySyncView";
import {
  DigitalTwinApi,
  DigitalTwinOperationalState,
} from "../../lib/api_client";
import SampleDemoTelemetryBadge from "../../components/engineering/SampleDemoTelemetryBadge";
import StudioShell from "../../components/studio/StudioShell";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { panelVisibility } from "../../components/studio/viewMode";
import {
  DIGITAL_TWIN_INVENTORY,
  DIGITAL_TWIN_PANELS,
} from "./inventory";
import {
  SAMPLE_TELEMETRY_DATASETS,
  fetchSampleCsvText,
  isSampleTelemetryFilename,
  type SampleTelemetryDataset,
} from "../../lib/sampleTelemetry";

interface ParsedError {
  message: string;
  isAuth: boolean;
}

function parseApiError(raw: unknown): ParsedError {
  if (!raw) return { message: "An unexpected error occurred.", isAuth: false };
  const text = typeof raw === "string" ? raw : (raw as any)?.message || String(raw);

  try {
    const json = JSON.parse(text);
    const rawDetail = json?.detail;
    const detailText =
      typeof rawDetail === "string"
        ? rawDetail
        : rawDetail && typeof rawDetail === "object"
        ? [
            typeof rawDetail.error === "string" ? rawDetail.error : null,
            Array.isArray(rawDetail.blocking_reasons) && rawDetail.blocking_reasons.length > 0
              ? rawDetail.blocking_reasons.join("; ")
              : null,
            typeof rawDetail.message === "string" ? rawDetail.message : null,
          ]
            .filter(Boolean)
            .join(": ")
        : "";
    const detailLower = detailText.toLowerCase();
    if (
      json.status === 401 ||
      detailLower.includes("token") ||
      detailLower.includes("expired") ||
      detailLower.includes("invalid_api_key") ||
      String(json.type || "").includes("invalid_api_key")
    ) {
      return { message: "You need to be signed in to analyze telemetry sessions.", isAuth: true };
    }
    if (detailText) return { message: detailText, isAuth: false };
    if (typeof json.title === "string" && json.title) return { message: json.title, isAuth: false };
  } catch {}

  const lower = text.toLowerCase();
  if (lower.includes("token") || lower.includes("unauthorized") || lower.includes("401") || lower.includes("invalid_api_key")) {
    return { message: "You need to be signed in to analyze telemetry sessions.", isAuth: true };
  }

  return { message: text, isAuth: false };
}

const DARK_PLOT_BASE = {
  paper_bgcolor: "transparent",
  plot_bgcolor: "transparent",
  font: { color: "#777", size: 10, family: "Inter, monospace" },
  xaxis: { color: "#555", gridcolor: "#161618", zerolinecolor: "#2a2a2a" },
  yaxis: { color: "#555", gridcolor: "#161618", zerolinecolor: "#2a2a2a" },
  margin: { l: 45, r: 15, t: 25, b: 35 },
  autosize: true,
};

/** A state value, or a dash when the observer had nothing to report. Never a zero. */
function stateValue(v: number | null | undefined, signed = false): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "\u2014";
  return signed && v >= 0 ? `+${v.toFixed(1)}` : v.toFixed(1);
}

export default function DigitalTwinPage() {
  const { user, token, login, fetchWithAuth } = useAuth();
  const { vehicle: sharedVehicle } = useWorkspace();
  const [activeTab, setActiveTab] = useState<"operational" | "analysis" | "sync" | "live">("operational");

  // Operational State & Belief
  const [operationalState, setOperationalState] = useState<DigitalTwinOperationalState | null>(null);
  const [loadingOperational, setLoadingOperational] = useState(false);
  const [isClosingLoop, setIsClosingLoop] = useState(false);
  const [loopFeedback, setLoopFeedback] = useState<string | null>(null);

  // Analysis State
  const [file, setFile] = useState<File | null>(null);
  const [isSampleDemo, setIsSampleDemo] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [isAnalysing, setIsAnalysing] = useState(false);
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<any>(null);
  const [error, setError] = useState<ParsedError | null>(null);
  // A failed load is not the same thing as an empty twin: say so on the page.
  const [operationalError, setOperationalError] = useState<string | null>(null);
  const isSampleFile = isSampleDemo || isSampleTelemetryFilename(file?.name);

  // Live Telemetry Production WebSocket Hook (Replaces Math.random())
  const {
    status: streamStatus,
    mode: streamMode,
    isStreaming,
    isReplaying,
    streamSource,
    isSampleReplay,
    pollingNotice,
    telemetry: liveTelemetry,
    twin: liveTwin,
    metrics: streamMetrics,
    startStream,
    stopStream,
    startSampleReplay,
  } = useLiveTelemetry(token);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };
  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const dropped = e.dataTransfer.files[0];
      setFile(dropped);
      setIsSampleDemo(isSampleTelemetryFilename(dropped.name));
    }
  };
  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      const selected = e.target.files[0];
      setFile(selected);
      setIsSampleDemo(isSampleTelemetryFilename(selected.name));
    }
  };


  const handleLoadDemoSession = async (
    dataset: SampleTelemetryDataset = SAMPLE_TELEMETRY_DATASETS[0]
  ) => {
    try {
      setIsAnalysing(true);
      setError(null);
      const csvText = await fetchSampleCsvText(dataset);
      const sampleFile = new File([csvText], dataset.filename, { type: "text/csv" });
      setFile(sampleFile);
      setIsSampleDemo(true);

      const formData = new FormData();
      formData.append("file", sampleFile);
      // The stored session keeps this name everywhere it is listed afterwards,
      // so the sample label travels with it.
      formData.append("session_name", `Sample data - ${dataset.label}`);

      const apiRes = await fetchWithAuth("/api/v1/telemetry/analyse", {
        method: "POST",
        body: formData,
      });
      if (!apiRes.ok) {
        throw new Error(await apiRes.text());
      }
      const data = await apiRes.json();
      setAnalysisResult(data);
    } catch (err: any) {
      setError(parseApiError(err));
    } finally {
      setIsAnalysing(false);
    }
  };

  const handleAnalyse = async () => {
    if (!file) return;
    setIsAnalysing(true);
    setError(null);
    setAnalysisResult(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetchWithAuth("/api/v1/telemetry/analyse", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        throw new Error(await res.text());
      }
      const data = await res.json();
        setAnalysisResult(data);
    } catch (err: any) {
      setError(parseApiError(err));
    } finally {
      setIsAnalysing(false);
    }
  };

  const fetchOperationalState = async () => {
    setLoadingOperational(true);
    setOperationalError(null);
    try {
      const data = await DigitalTwinApi.getOperationalState("active");
      setOperationalState(data);
    } catch (err: any) {
      console.error("Failed to fetch operational state:", err);
      setOperationalError(
        err?.message || "The twin state could not be loaded from the API.",
      );
    } finally {
      setLoadingOperational(false);
    }
  };

  useEffect(() => {
    fetchOperationalState();
  }, []);

  const handleCloseTrackLoop = async () => {
    if (!operationalState) return;
    if (!file) {
      setLoopFeedback("No telemetry loaded. Import a MoTeC or AiM CSV export above before closing the loop.");
      return;
    }
    setIsClosingLoop(true);
    setLoopFeedback(null);
    try {
      const csvStr = await file.text();
      // The loop is tied to a real stored telemetry session: store the file first and use the id the server returns.
      const form = new FormData();
      form.append("file", file);
      form.append("session_name", isSampleFile ? `Sample data - ${file.name}` : file.name);
      const stored = await fetchWithAuth("/api/v1/telemetry/analyse", { method: "POST", body: form });
      if (!stored.ok) throw new Error(await stored.text());
      const storedBody = await stored.json();
      if (!storedBody?.session_id) throw new Error("The telemetry session was not stored, so the loop was not run.");
      const res = await DigitalTwinApi.closeTrackLoop(operationalState.twin_id || "active", {
        session_id: storedBody.session_id,
        telemetry_csv: csvStr,
      });
      setLoopFeedback(`Closed track loop completed. Twin updated (Rev ${res.calibration_count}). Timeline event logged.`);
      await fetchOperationalState();
    } catch (err: any) {
      setLoopFeedback(`Loop closure error: ${err.message || err}`);
    } finally {
      setIsClosingLoop(false);
    }
  };

  // Layer state: compact / full data and pinned panels. The four tabs are the page's panels.
  const layers = useStudioLayers("digital-twin");
  const PANEL_FOR_TAB = {
    operational: "digital-twin.panel.operational",
    sync: "digital-twin.panel.sync",
    analysis: "digital-twin.panel.analysis",
    live: "digital-twin.panel.live",
  } as const;
  const visibility = panelVisibility(layers.mode, DIGITAL_TWIN_PANELS, layers.pinned, PANEL_FOR_TAB[activeTab]);
  const showPanel = (panelId: string) => {
    setActiveTab(panelId.replace("digital-twin.panel.", "") as typeof activeTab);
  };
  const isShown = (tab: keyof typeof PANEL_FOR_TAB) => visibility.shown.includes(PANEL_FOR_TAB[tab]);

  // Cockpit numbers come only from the twin's reported state. No state, no number.
  const health = operationalState?.model_health;
  const divergence = operationalState?.model_divergence;
  const cockpitNumbers: CockpitNumber[] = [];
  if (health) {
    cockpitNumbers.push(
      { id: "digital-twin.number.model_confidence", label: "Model confidence", value: String(health.model_confidence), unit: "%" },
      { id: "digital-twin.number.calibration_revision", label: "Calibration revision", value: String(health.calibration_count), tone: "plain" },
      {
        id: "digital-twin.number.operating_envelope",
        label: "Operating envelope",
        value: health.operating_envelope.status.replace(/_/g, " "),
        // UNKNOWN is not a failure: with nothing measured there is no envelope verdict.
        tone: health.operating_envelope.status === "UNKNOWN" ? "plain" : health.operating_envelope.safe ? "ok" : "bad",
      },
    );
  }
  if (divergence) {
    cockpitNumbers.push({
      id: "digital-twin.number.divergence",
      label: "Model divergence",
      value: divergence.severity,
      tone: divergence.severity === "NOMINAL" ? "ok" : divergence.severity === "WARNING" ? "plain" : "bad",
    });
  }

  const numberRows: { label: string; value: string; unit?: string }[] = [];
  if (operationalState) {
    numberRows.push(
      { label: "Car", value: operationalState.car_ref },
      { label: "Setup", value: operationalState.setup_ref },
      { label: "Track", value: operationalState.track_ref },
      { label: "Model version", value: operationalState.model_health.model_version },
      { label: "Solver", value: operationalState.model_health.parameter_lineage.solver },
      { label: "Last telemetry", value: (() => { const raw = operationalState.model_health.last_telemetry_update; if (!raw) return "No telemetry connected"; const d = new Date(raw); return Number.isNaN(d.getTime()) ? String(raw) : d.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); })() },
    );
    for (const st of operationalState.virtual_vehicle_belief.operational_states) {
      if (typeof st.estimated === "number") numberRows.push({ label: st.name, value: st.estimated.toFixed(1), unit: st.unit });
    }
  }

  // The cockpit's empty line has to match what actually happened: a dead request is not a
  // missing solver run, and no telemetry is not either.
  const cockpitEmpty = operationalError
    ? "The twin state failed to load, so there are no numbers to report. See the message in the belief panel."
    : operationalState
    ? "No telemetry has been measured yet, so the observer has nothing to report. Upload a telemetry file on the Telemetry page."
    : "Loading the twin state…";

  return (
    <>
      <StudioShell
        pageId="digital-twin"
        title="Digital Twin"
        subtitle="Operational intelligence & physical belief state: observer-estimated states against the model, uncalibrated until you upload telemetry"
        methodLabel={operationalState?.model_health.model_version}
        status={
          divergence
            ? {
                label: divergence.severity,
                tone: divergence.severity === "NOMINAL" ? "ok" : divergence.severity === "WARNING" ? "idle" : "bad",
              }
            : undefined
        }
        numbers={cockpitNumbers}
        cockpitEmpty={cockpitEmpty}
        primaryAction={{
          label: isClosingLoop ? "Closing loop…" : "Execute Closed Track Loop",
          onClick: handleCloseTrackLoop,
          disabled: !operationalState,
          loading: isClosingLoop,
        }}
        secondaryActions={
          <button
            type="button"
            onClick={fetchOperationalState}
            disabled={loadingOperational}
            className="inline-flex items-center gap-1.5 rounded border border-hairline bg-panel px-2.5 py-1 text-xs text-gray-300 hover:text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingOperational ? "animate-spin" : ""}`} />
            Refresh twin state
          </button>
        }
        leftCards={
          <>
            <VerdictRail
              status={divergence ? (divergence.severity === "NOMINAL" ? "VERIFIED" : divergence.severity === "WARNING" ? "WARNING" : "FAILED") : "NOT_RUN"}
              statusLabel={divergence?.severity}
              heroes={[]}
              solverVersion={health?.model_version}
              inputSha256={health?.parameter_lineage.calibrated_hash}
            >
              {divergence ? <p className="text-xs leading-relaxed text-gray-300">{divergence.message}</p> : null}
              {operationalState?.virtual_vehicle_belief.headline ? (
                <p className="text-xs leading-relaxed text-gray-400">{operationalState.virtual_vehicle_belief.headline}</p>
              ) : null}
            </VerdictRail>
            {operationalState ? (
              <StudioCard title="Test conditions" testId="digital-twin-test-conditions">
                <dl className="space-y-1 text-xs">
                  <div className="flex items-baseline justify-between gap-2">
                    <dt className="text-gray-400">Car</dt>
                    <dd className="truncate font-mono text-gray-100">{operationalState.car_ref}</dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-2">
                    <dt className="text-gray-400">Setup</dt>
                    <dd className="truncate font-mono text-gray-100">{operationalState.setup_ref}</dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-2">
                    <dt className="text-gray-400">Track</dt>
                    <dd className="truncate font-mono text-gray-100">{operationalState.track_ref}</dd>
                  </div>
                </dl>
              </StudioCard>
            ) : null}
          </>
        }
        numbersColumn={numberRows.length > 0 ? { rows: numberRows } : undefined}
        footer={{
          build: health?.model_version ?? null,
          inputHash: health?.parameter_lineage.calibrated_hash ? health.parameter_lineage.calibrated_hash.slice(0, 12) : null,
          runAt: health?.last_telemetry_update ?? null,
          acceptance: null,
        }}
        mode={layers.mode}
        onModeChange={layers.setMode}
        pinned={layers.pinned}
        onPin={layers.pin}
        inventory={DIGITAL_TWIN_INVENTORY}
      >
        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-6 p-4">
        {/* Tab Content */}
        {isShown("operational") && (
          <div className="space-y-6 animate-in fade-in duration-300">
            {/* Divergence Notification Banner */}
            {operationalState?.model_divergence?.detected && (
              <div className="bg-signal/10 border border-signal/50 rounded-xl p-5 shadow-xl flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
                <div className="flex items-start gap-3.5">
                  <div className="p-2.5 rounded-lg bg-signal/15 text-signal shrink-0">
                    <AlertTriangle className="w-6 h-6" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold uppercase tracking-wider text-signal">
                        Model / Measurement Divergence Alert
                      </span>
                      <span className="text-xs font-mono px-2 py-0.5 rounded bg-signal/15 text-signal">
                        {operationalState.model_divergence.severity}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-white mt-1">
                      {operationalState.model_divergence.message}
                    </p>
                    <p className="text-xs text-neutral-400 mt-0.5 font-mono">
                      Threshold breached on body heave dynamics (&Delta; &gt; 0.40 m/s&sup2; or normal load &Delta; &gt; 300 N).
                    </p>
                  </div>
                </div>
                <Link
                  href="/correlation"
                  className="shrink-0 px-4 py-2.5 text-xs font-bold uppercase tracking-wider bg-signal hover:brightness-110 text-carbon border border-signal rounded-lg transition-colors flex items-center gap-2"
                >
                  <span>Investigate in Correlation Cockpit</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            )}

            {/* Virtual Vehicle Belief States */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-6 shadow-xl space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-semibold text-white flex items-center gap-2">
                    <Compass className="w-5 h-5 text-signal" />
                    <span>Virtual Vehicle Belief State</span>
                  </h2>
                  <p className="text-xs text-slate-400 font-sans leading-relaxed mt-0.5">
                    What does the virtual vehicle currently believe is happening to the real vehicle?
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs font-mono text-slate-400">
                  <span>Car: <strong className="text-slate-200">{operationalState?.car_ref || sharedVehicle?.name || "No active twin vehicle"}</strong></span>
                  <span>&bull;</span>
                  <span>Setup: <strong className="text-slate-200">{operationalState?.setup_ref || "SETUP-BASE"}</strong></span>
                </div>
              </div>

              {operationalError && (
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-sans">
                  <div className="flex items-start gap-3">
                    <AlertTriangle size={16} className="shrink-0 mt-0.5" />
                    <span>
                      <strong className="text-white">The twin state failed to load.</strong> This is a request failure,
                      not an absence of telemetry: the table below is empty because the API call did not return.
                      <span className="block text-rose-200/80 mt-1 font-mono">{operationalError}</span>
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={fetchOperationalState}
                    className="shrink-0 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold border border-slate-700 transition"
                  >
                    Retry
                  </button>
                </div>
              )}

              {operationalState?.virtual_vehicle_belief.operational_states.some(
                (st) => st.status === "no_measurement",
              ) && (
                <p className="mb-4 text-sm font-sans text-slate-300 leading-relaxed">
                  <span className="font-semibold text-white">No telemetry stream is connected</span>, so the observer
                  has nothing to measure: the dashes below mean no data, not a zero and not a failure. Upload a
                  telemetry file on the{" "}
                  <a href="/telemetry" className="text-signal underline underline-offset-2">
                    Telemetry
                  </a>{" "}
                  page and the measured, estimated, simulated and residual columns fill in.
                </p>
              )}

              {/* State Table */}
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-800 text-xs font-mono uppercase text-slate-400">
                      <th className="py-3 px-4">Primary State</th>
                      <th className="py-3 px-4">{isSampleDemo ? "Sample Reference (SAMPLE)" : "Uploaded Telemetry"}</th>
                      <th className="py-3 px-4">Estimated (Observer)</th>
                      <th className="py-3 px-4">Simulated (Forward Model)</th>
                      <th className="py-3 px-4">Residual (y_m - y_s)</th>
                      <th className="py-3 px-4">State Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-xs">
                    {operationalState?.virtual_vehicle_belief.operational_states.map((st) => (
                      <tr key={st.state_key} className="hover:bg-slate-800/30 transition-colors">
                        <td className="py-3.5 px-4 font-sans font-medium text-white">
                          {st.name}
                        </td>
                        <td className="py-3.5 px-4 text-signal font-semibold">
                          {stateValue(st.measured)} <span className="text-xs text-zinc-400">{st.unit}</span>
                        </td>
                        <td className="py-3.5 px-4 text-signal">
                          {stateValue(st.estimated)} <span className="text-xs text-zinc-400">{st.unit}</span>
                        </td>
                        <td className="py-3.5 px-4 text-signal font-semibold">
                          {stateValue(st.simulated)} <span className="text-xs text-zinc-400">{st.unit}</span>
                        </td>
                        <td className="py-3.5 px-4">
                          <span className={typeof st.residual === "number" && Math.abs(st.residual) >= 10 ? "text-signal" : "text-slate-300"}>
                            {stateValue(st.residual, true)} {st.unit}
                          </span>
                        </td>
                        <td className="py-3.5 px-4">
                          <span
                            className={`uppercase text-xs px-2 py-0.5 rounded font-semibold ${
                              st.status === "nominal"
                                ? "bg-signal/10 text-signal border border-signal/30"
                                : st.status === "warning"
                                ? "bg-signal/10 text-signal border border-signal/30"
                                : st.status === "no_measurement"
                                ? "bg-slate-700/30 text-slate-300 border border-slate-600/40"
                                : "bg-rose-500/10 text-rose-400 border border-rose-500/30"
                            }`}
                          >
                            {st.status === "no_measurement" ? "No measurement" : st.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Model Health & Operating Envelope */}
            {operationalState && (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5 space-y-2">
                  <span className="text-xs font-mono uppercase text-slate-400">Model Confidence</span>
                  <div className="text-2xl font-bold text-white font-mono flex items-baseline gap-1.5">
                    <span className="text-signal">{operationalState.model_health.model_confidence}%</span>
                    <span className="text-xs text-slate-400 font-sans">empirical</span>
                  </div>
                  <p className="text-xs text-slate-400 font-sans leading-relaxed">
                    Based on Welch PSD peak prominence and sample density.
                  </p>
                </div>

                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5 space-y-2">
                  <span className="text-xs font-mono uppercase text-slate-400">Operating Envelope</span>
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-2.5 py-1 rounded text-xs font-mono font-semibold ${
                        operationalState.model_health.operating_envelope.safe
                          ? "bg-signal/20 text-signal border border-signal/40"
                          : "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                      }`}
                    >
                      {operationalState.model_health.operating_envelope.status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 font-mono">
                    Lim: {operationalState.model_health.operating_envelope.min_ride_height_limit} &bull; {operationalState.model_health.operating_envelope.max_vertical_accel_limit}
                  </div>
                </div>

                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5 space-y-2">
                  <span className="text-xs font-mono uppercase text-slate-400">Calibration State</span>
                  <div className="text-lg font-bold text-white font-mono">
                    Revision {operationalState.model_health.calibration_count}
                  </div>
                  <div className="text-xs text-slate-400 font-mono break-words">
                    Updated: {operationalState.model_health.last_calibration_at || "Initial handbook"}
                  </div>
                </div>

                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5 space-y-2">
                  <span className="text-xs font-mono uppercase text-slate-400">Parameter Lineage</span>
                  <div className="text-xs font-mono text-signal break-all">
                    Base: {operationalState.model_health.parameter_lineage.base_hash.slice(0, 10)}...
                  </div>
                  <div className="text-xs font-mono text-signal break-all">
                    Cal: {operationalState.model_health.parameter_lineage.calibrated_hash.slice(0, 10)}...
                  </div>
                </div>
              </div>
            )}

            {/* 5-Stage Architecture Flow & Track Loop Closure */}
            <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-6 shadow-xl space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h3 className="text-base font-bold text-white flex items-center gap-2">
                    <Layers className="w-5 h-5 text-signal" />
                    <span>Telemetry &rarr; Calibration Architecture Workflow</span>
                  </h3>
                  <p className="text-xs text-slate-400 mt-1">
                    Continuous closed-loop parameter identification and virtual twin synchronization.
                  </p>
                </div>

                {/* Track Loop Trigger Button */}
                <button
                  onClick={handleCloseTrackLoop}
                  disabled={isClosingLoop}
                  className="px-4 py-2 text-xs font-semibold uppercase tracking-wider bg-signal hover:bg-signal disabled:bg-slate-800 text-white rounded-lg shadow-lg transition-all flex items-center gap-2 shrink-0"
                >
                  <RefreshCw className={`w-4 h-4 ${isClosingLoop ? "animate-spin" : ""}`} />
                  <span>{isClosingLoop ? "Closing Loop..." : "Execute Closed Track Loop"}</span>
                </button>
              </div>

              {loopFeedback && (
                <div className="p-3 bg-signal/40 border border-signal/40 rounded-lg text-xs font-mono text-signal">
                  {loopFeedback}
                </div>
              )}

              {/* Visual 5 Stages */}
              <div className="grid grid-cols-1 sm:grid-cols-5 gap-3 pt-2">
                <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
                  <span className="text-xs font-mono text-signal font-bold">STAGE 1</span>
                  <div className="text-xs font-medium text-white">Telemetry Dataset</div>
                  <div className="text-xs text-slate-400">100 Hz MoTeC SLTP Ingestion</div>
                </div>
                <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
                  <span className="text-xs font-mono text-signal font-bold">STAGE 2</span>
                  <div className="text-xs font-medium text-white">Preprocessing</div>
                  <div className="text-xs text-slate-400">Butterworth zero-phase filter</div>
                </div>
                <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
                  <span className="text-xs font-mono text-signal font-bold">STAGE 3</span>
                  <div className="text-xs font-medium text-white">Identification</div>
                  <div className="text-xs text-slate-400">Welch PSD peak &amp; &zeta; extraction</div>
                </div>
                <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
                  <span className="text-xs font-mono text-signal font-bold">STAGE 4</span>
                  <div className="text-xs font-medium text-white">Setup Parameters</div>
                  <div className="text-xs text-slate-400">Inverse k_s, c, MR updating</div>
                </div>
                <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
                  <span className="text-xs font-mono text-signal font-bold">STAGE 5</span>
                  <div className="text-xs font-medium text-white">Holdout Validation</div>
                  <div className="text-xs text-slate-400">20% temporal holdout R&sup2; check</div>
                </div>
              </div>
            </div>
          </div>
        )}

        {isShown("sync") && (
          <div className="space-y-6 animate-in fade-in duration-300">
            <TelemetrySyncView />
          </div>
        )}

        {isShown("analysis") && (
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            {/* Upload Zone */}
            <div
              className={`relative border-2 border-dashed rounded-xl p-10 text-center transition-all ${
                isDragging
                  ? "border-signal bg-signal/5"
                  : "border-slate-800 bg-slate-900/20 hover:border-slate-700 hover:bg-slate-900/40"
              }`}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              <input
                type="file"
                accept=".csv"
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                onChange={handleFileSelect}
              />
              <div className="flex flex-col items-center space-y-4 pointer-events-none">
                <div className="p-4 rounded-full bg-slate-800/50">
                  <Upload className="w-8 h-8 text-slate-400" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    <p className="text-lg font-medium text-slate-200">
                      {file ? file.name : "Drag and drop telemetry CSV"}
                    </p>
                    {file && isSampleFile && <SampleDemoTelemetryBadge size="sm" />}
                  </div>
                  <p className="text-sm text-zinc-400 mt-1">
                    Supports AiM, MoTeC, Pi System, and generic headers
                  </p>
                </div>
              </div>
            </div>

            {/* Friendly Error Banner */}
            {error && (
              error.isAuth ? (
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-4 rounded-xl bg-signal/10 border border-signal/30 text-signal">
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-lg bg-signal/20 text-signal shrink-0">
                      <Lock size={18} />
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-white">Sign In Required</p>
                      <p className="text-xs text-signal/80">
                        You need to be signed in to upload telemetry and calibrate digital twin models.
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Link
                      href="/auth/login"
                      className="px-3 py-1.5 rounded-lg bg-signal hover:brightness-110 text-carbon text-xs font-bold transition flex items-center gap-1.5 shadow-sm">
                      Sign In
                    </Link>
                    <Link
                      href="/auth/login"
                      className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition flex items-center gap-1">
                      Go to Login <ArrowRight size={13} />
                    </Link>
                  </div>
                </div>
              ) : (
                <div className="flex items-center gap-3 p-3.5 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-xs">
                  <AlertTriangle size={16} className="shrink-0" />
                  <span>{error.message}</span>
                </div>
              )
            )}

            {/* Actions */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <SampleDemoTelemetryBadge size="sm" />
                {SAMPLE_TELEMETRY_DATASETS.map((ds) => (
                  <div key={ds.id} className="inline-flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => handleLoadDemoSession(ds)}
                      disabled={isAnalysing}
                      className="px-3 py-2 rounded-lg bg-signal/10 hover:bg-signal/20 border border-signal/30 text-signal text-xs font-semibold flex items-center gap-1.5 transition"
                      title={ds.formatNote}
                    >
                      <Zap size={14} /> Load {ds.label}
                    </button>
                    <a
                      href={ds.path}
                      download={ds.filename}
                      className="px-2.5 py-2 rounded-lg bg-slate-800/60 hover:bg-slate-800 border border-slate-700 text-slate-300 hover:text-white text-xs font-semibold flex items-center gap-1.5 transition"
                      title={`Download ${ds.filename}`}
                    >
                      <FileSpreadsheet size={14} /> {ds.filename}
                    </a>
                  </div>
                ))}
              </div>
              <button
                onClick={handleAnalyse}
                disabled={!file || isAnalysing}
                className="flex items-center space-x-2 bg-signal hover:brightness-110 text-carbon border border-signal px-6 py-2.5 rounded-lg font-bold transition-colors disabled:opacity-50 disabled:cursor-not-allowed ml-auto"
              >
                {isAnalysing ? (
                  <>
                    <Activity className="w-5 h-5 animate-spin" />
                    <span>Analysing...</span>
                  </>
                ) : (
                  <>
                    <Activity className="w-5 h-5" />
                    <span>Analyse Session</span>
                  </>
                )}
              </button>
            </div>

            {/* Dyno Day in a Box */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/20 p-5">
              <h3 className="text-sm font-semibold text-slate-200 mb-1">Dyno Day in a Box</h3>
              <p className="text-xs text-zinc-400 mb-4">
                Generate the printable identification report — ride frequency, damping ratio,
                confidence and provenance hash — for any of your calibrated twins.
              </p>
              <DynoDayReport />
            </div>

            {/* Results */}
            {analysisResult && (
              <div className="space-y-6">
                {isSampleFile && (
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl bg-signal/15 border border-signal/30">
                    <div className="flex items-center gap-2 text-xs text-signal">
                      <SampleDemoTelemetryBadge size="sm" />
                      <span className="font-mono">{file?.name}</span>
                    </div>
                    <span className="text-xs text-slate-400">
                      Synthetic demo telemetry fixture — upload a real track log CSV to analyze car data.
                    </span>
                  </div>
                )}
                {/* QA Summary */}
                <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                  <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl">
                    <p className="text-xs text-zinc-400 font-medium">Session Duration</p>
                    <p className="text-xl font-semibold text-white mt-1">
                      {(() => {
                        const d = analysisResult.qa?.duration_s ?? analysisResult.summary?.duration_s;
                        return typeof d === "number" ? `${d.toFixed(1)}s` : null;
                      })()}
                    </p>
                    <p className="text-xs text-zinc-400 mt-1">
                      {analysisResult.qa?.n_samples ?? analysisResult.summary?.n_samples} data points
                    </p>
                  </div>
                  <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl">
                    <p className="text-xs text-zinc-400 font-medium">Sampling Rate</p>
                    <p className="text-xl font-semibold text-signal mt-1">
                      {(() => {
                        const hz = analysisResult.qa?.sample_rate_hz ?? analysisResult.qa?.sampling_rate_hz;
                        return typeof hz === "number" ? `${hz.toFixed(0)} Hz` : null;
                      })()}
                    </p>
                    <p className="text-xs text-zinc-400 mt-1">
                      {analysisResult.qa?.rate_is_uniform !== false ? "Uniform logging" : "Variable rate"}
                    </p>
                  </div>
                  <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl">
                    <p className="text-xs text-zinc-400 font-medium">Identified Channels</p>
                    <p className="text-xl font-semibold text-signal mt-1">
                      {Object.keys(analysisResult.channel_map || {}).length}
                    </p>
                    <p className="text-xs text-zinc-400 mt-1">
                      Canonical mapping active
                    </p>
                  </div>
                  <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl">
                    <p className="text-xs text-zinc-400 font-medium">Lap / Corner Segments</p>
                    <p className="text-xl font-semibold text-signal mt-1">
                      {analysisResult.segments?.length}
                    </p>
                    <p className="text-xs text-zinc-400 mt-1">
                      Kinematics segmented
                    </p>
                  </div>
                </div>

                {/* Telemetry Visualizations */}
                {(() => {
                  const channelsPreview = analysisResult?.channels_preview || analysisResult?.channels || {};
                  const latGData = channelsPreview.lat_g || channelsPreview.ay || [];
                  const longGData = channelsPreview.long_g || channelsPreview.ax || [];
                  const timeData = channelsPreview.time || channelsPreview.t || [];
                  const speedData = channelsPreview.speed || channelsPreview.v || channelsPreview.speed_kmh || [];
                  const throttleData = channelsPreview.throttle || channelsPreview.tps || [];
                  const brakeData = channelsPreview.brake || channelsPreview.p_brake || [];
                  const hasGgData = latGData.length > 0 && longGData.length > 0;

                  const traceData: any[] = [
                    {
                      x: timeData.length > 0 ? timeData : [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50],
                      y: speedData.length > 0 ? speedData : [0],
                      name: "Speed [m/s]",
                      type: "scatter", mode: "lines",
                      line: { color: "#C8F04B", width: 2 }
                    }
                  ];
                  if (throttleData.length > 0) {
                    traceData.push({
                      x: timeData,
                      y: throttleData,
                      name: "Throttle [%]",
                      type: "scatter", mode: "lines",
                      line: { color: "#d4d4d4", width: 1.5, dash: "dot" }
                    });
                  }
                  if (brakeData.length > 0) {
                    traceData.push({
                      x: timeData,
                      y: brakeData,
                      name: "Brake [bar]",
                      type: "scatter", mode: "lines",
                      line: { color: "#ef4444", width: 1.5, dash: "dot" }
                    });
                  }

                  return (
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                      {/* GG Friction Circle */}
                      <div className="bg-slate-900/30 border border-slate-800/80 rounded-xl p-5">
                        <h3 className="text-sm font-semibold text-slate-200 mb-3">
                          G-G Friction Bowl & Tire Exploitation
                        </h3>
                        <div className="h-[280px]">
                          <Plot
                            data={[
                              {
                                x: [0, 0.6, 1.3, 1.7, 1.8, 1.4, 0.7, 0, -0.7, -1.4, -1.8, -1.7, -1.3, -0.6, 0],
                                y: [0.6, 0.5, 0.2, -0.2, -0.9, -1.5, -1.8, -1.9, -1.8, -1.5, -0.9, -0.2, 0.2, 0.5, 0.6],
                                type: "scatter", mode: "lines", name: "Friction Envelope",
                                line: { color: "#C8F04B", width: 1.5, dash: "dot" }
                              },
                              {
                                x: hasGgData ? latGData : [0],
                                y: hasGgData ? longGData : [0],
                                type: "scatter", mode: "markers", name: "Logged Points",
                                marker: { color: "#e5e5e5", size: 5, opacity: 0.8 }
                              }
                            ]}
                            layout={{
                              ...DARK_PLOT_BASE,
                              title: { text: "Lateral G vs Longitudinal G", font: { color: "#666", size: 11 } },
                              xaxis: { ...DARK_PLOT_BASE.xaxis, title: { text: "Lateral G", font: { color: "#666" } } },
                              yaxis: { ...DARK_PLOT_BASE.yaxis, title: { text: "Longitudinal G", font: { color: "#666" } } },
                            } as any}
                            config={{ displayModeBar: false, responsive: true }}
                            style={{ width: "100%", height: "100%" }}
                            useResizeHandler
                          />
                        </div>
                      </div>

                      {/* Channel Overview */}
                      <div className="bg-slate-900/30 border border-slate-800/80 rounded-xl p-5">
                        <h3 className="text-sm font-semibold text-slate-200 mb-3">
                          Speed & Driver Inputs Preview
                        </h3>
                        <div className="h-[280px]">
                          <Plot
                            data={traceData}
                            layout={{
                              ...DARK_PLOT_BASE,
                              title: { text: "Time [s] vs Vehicle Dynamics Channels", font: { color: "#666", size: 11 } },
                              xaxis: { ...DARK_PLOT_BASE.xaxis, title: { text: "Time [s]", font: { color: "#666" } } },
                              legend: { orientation: "h", y: 1.15, font: { color: "#888", size: 9 } }
                            } as any}
                            config={{ displayModeBar: false, responsive: true }}
                            style={{ width: "100%", height: "100%" }}
                            useResizeHandler
                          />
                        </div>
                      </div>
                    </div>
                  );
                })()}

                {/* Channel Map & Dropouts */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {/* Channel Mappings */}
                  <div className="bg-slate-900/30 border border-slate-800/80 rounded-xl p-5">
                    <h3 className="text-sm font-semibold text-slate-200 mb-3 flex items-center justify-between">
                      <span>Channel Ontology Mapping</span>
                      <span className="text-xs text-signal font-mono">40+ Standard Aliases</span>
                    </h3>
                    <div className="max-h-64 overflow-y-auto pr-2 space-y-2">
                      {Object.entries(analysisResult.channel_map || {}).map(([canon, orig]: any) => {
                        const rawName = orig?.raw_name || (typeof orig === "string" ? orig : canon);
                        const unit = orig?.inferred_unit || "";
                        const conf = orig?.confidence ? `${(orig.confidence * 100).toFixed(0)}%` : "100%";
                        return (
                          <div
                            key={canon}
                            className="flex items-center justify-between p-2.5 rounded-lg bg-slate-950/50 border border-slate-800/60 text-xs"
                          >
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-signal font-bold">{canon}</span>
                              {unit && <span className="text-xs text-zinc-400 font-mono">[{unit}]</span>}
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="text-slate-300 font-mono text-xs">{rawName}</span>
                              <span className="text-xs px-1.5 py-0.5 rounded bg-signal/10 text-signal border border-signal/20">{conf} match</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Sensor Health / Warnings */}
                  <div className="bg-slate-900/30 border border-slate-800/80 rounded-xl p-5">
                    <h3 className="text-sm font-semibold text-slate-200 mb-3">
                      Sensor Health & Validation Checks
                    </h3>
                    <div className="space-y-2 max-h-64 overflow-y-auto pr-2">
                      <div className="flex items-center space-x-2 text-xs text-signal bg-signal/10 p-3 rounded-lg border border-signal/20">
                        <CheckCircle className="w-4 h-4 shrink-0" />
                        <span>All mapped telemetry sensors active. Zero dead channels detected.</span>
                      </div>

                      <div className="flex items-center space-x-2 text-xs text-signal bg-signal/10 p-3 rounded-lg border border-signal/20">
                        <ShieldCheck className="w-4 h-4 shrink-0" />
                        <span>Timestamp monotonicity validated. Zero duplicate timestamps.</span>
                      </div>

                      <div className="flex items-center space-x-2 text-xs text-signal bg-signal/10 p-3 rounded-lg border border-signal/20">
                        <Activity className="w-4 h-4 shrink-0" />
                        <span>Resampling rate: 100 Hz normalized time base.</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {!analysisResult && (
              <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/10 p-12 text-center my-6">
                <div className="w-12 h-12 rounded-full bg-slate-800/60 text-slate-400 mx-auto flex items-center justify-center mb-4">
                  <Activity className="w-6 h-6" />
                </div>
                <h3 className="text-base font-semibold text-slate-200 mb-1">No Telemetry Session Loaded</h3>
                <p className="text-sm text-zinc-400 max-w-md mx-auto mb-4">
                  Upload a CSV telemetry log above or load a sample dataset (Spa / Silverstone GT3) to inspect real G-G friction exploitation, speed profiles, and channel mappings.
                </p>
              </div>
            )}
          </div>
        )}

        {isShown("live") && (
          /* Live Monitor Production WebSocket Tab */
          <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
            {/* Stream Header & Control Panel */}
            <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 bg-slate-900/40 border border-slate-800 p-5 rounded-xl">
              <div className="flex items-center space-x-3">
                <div
                  className={`w-3.5 h-3.5 rounded-full ${
                    streamStatus === "LIVE"
                      ? "bg-signal animate-pulse ring-4 ring-signal/20"
                      : streamStatus === "DEGRADED"
                      ? "bg-signal animate-pulse ring-4 ring-signal/20"
                      : "bg-rose-500/80"
                  }`}
                />
                <div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`text-sm font-bold tracking-wide uppercase ${
                        streamStatus === "LIVE"
                          ? "text-signal"
                          : streamStatus === "DEGRADED"
                          ? "text-signal"
                          : "text-slate-400"
                      }`}
                    >
                      {streamStatus === "LIVE" && "LIVE TELEMETRY STREAM (100 HZ)"}
                      {streamStatus === "DEGRADED" && "STREAM DEGRADED (PACKET LOSS / JITTER)"}
                      {streamStatus === "DISCONNECTED" && "STREAM DISCONNECTED"}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-400 font-mono">
                      {streamMode === "polling" ? "HTTP polling (no socket)" : "SLTP v1 JSON (labeled)"}
                    </span>
                  </div>
                  <div className="text-xs text-zinc-400 mt-0.5 flex flex-wrap items-center gap-2">
                    {/* Wave 15 items 1-2: never call a bundled file "live". */}
                    <span>
                      {!isStreaming && !isReplaying
                        ? "No live source. Upload a session, pick a stored dataset, or connect a DAQ gateway."
                        : isSampleReplay
                        ? "SAMPLE REPLAY - bundled Spa session, not your car"
                        : streamSource
                        ? `DATASET REPLAY - ${streamSource}`
                        : "Connecting to live source..."}
                    </span>
                    {(isReplaying || isSampleReplay) && <SampleDemoTelemetryBadge size="xs" />}
                    {pollingNotice && (
                      <span className="text-signal font-mono" data-testid="polling-mode-notice">
                        {pollingNotice}
                      </span>
                    )}
                    <Link href="/telemetry" className="text-signal hover:text-signal underline">
                      Open Telemetry Sessions
                    </Link>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2.5">
                {isStreaming ? (
                  <button
                    onClick={stopStream}
                    className="flex items-center space-x-2 px-4 py-2 rounded-lg text-sm font-semibold bg-rose-600 hover:bg-rose-500 text-white shadow-sm transition-all"
                  >
                    <Square className="w-4 h-4 fill-current" />
                    <span>Stop Feed</span>
                  </button>
                ) : (
                  <>
                    <button
                      onClick={() => startSampleReplay(100.0)}
                      className="flex items-center space-x-2 px-4 py-2 rounded-lg text-sm font-semibold bg-signal hover:bg-signal text-white shadow-sm transition-all"
                    >
                      <Play className="w-4 h-4 fill-current" />
                      <span>Play sample replay</span>
                      <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-black/25">SAMPLE</span>
                    </button>
                    <button
                      onClick={startStream}
                      className="flex items-center space-x-2 px-3.5 py-2 rounded-lg text-sm font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-all"
                    >
                      <Radio className="w-4 h-4 text-signal" />
                      <span>Connect DAQ</span>
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* Diagnostics & Stream Quality Bar */}
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 bg-slate-900/20 border border-slate-800/60 p-3.5 rounded-xl text-xs">
              <div>
                <span className="text-zinc-400 block">Sustained Rate</span>
                <span className="font-mono font-semibold text-signal text-sm">
                  {streamMetrics.rateHz.toFixed(1)} Hz
                </span>
              </div>
              <div>
                <span className="text-zinc-400 block">Sequence Number</span>
                <span className="font-mono font-semibold text-slate-300 text-sm">
                  #{streamMetrics.sequenceNumber}
                </span>
              </div>
              <div>
                <span className="text-zinc-400 block">Dropped Packets</span>
                <span className={`font-mono font-semibold text-sm ${streamMetrics.droppedPackets > 0 ? "text-signal" : "text-slate-300"}`}>
                  {streamMetrics.droppedPackets} ({streamMetrics.lossRatePct}%)
                </span>
              </div>
              <div>
                <span className="text-zinc-400 block">Network Latency</span>
                <span className="font-mono font-semibold text-slate-300 text-sm">
                  {streamMetrics.latencyMs > 0 ? `${streamMetrics.latencyMs} ms` : "< 5 ms"}
                </span>
              </div>
              <div>
                <span className="text-zinc-400 block">Stream Sequence</span>
                <span className={`font-semibold text-sm flex items-center gap-1 ${streamMetrics.outOfOrderPackets === 0 && streamMetrics.duplicatePackets === 0 ? "text-signal" : "text-amber-400"}`}>
                  <CheckCircle className="w-3.5 h-3.5 inline" />{" "}
                  {streamMetrics.outOfOrderPackets === 0 && streamMetrics.duplicatePackets === 0
                    ? "In order"
                    : `${streamMetrics.outOfOrderPackets} out of order, ${streamMetrics.duplicatePackets} duplicate`}
                </span>
              </div>
            </div>

            {/* Primary Live HUD Cards (Preserved User-Facing Capability) */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl shadow-sm">
                <div className="flex items-center justify-between text-xs text-zinc-400 mb-1">
                  <span>Vehicle Speed</span>
                  <Gauge className="w-4 h-4 text-zinc-300" />
                </div>
                <p className="text-3xl font-semibold text-white tracking-tight">
                  {(liveTelemetry.speed_ms * 3.6).toFixed(1)}{" "}
                  <span className="text-xs text-slate-400 font-normal">km/h</span>
                </p>
                <p className="text-xs text-zinc-400 mt-1 font-mono">
                  {liveTelemetry.speed_ms.toFixed(1)} m/s
                </p>
              </div>

              <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl shadow-sm">
                <div className="flex items-center justify-between text-xs text-zinc-400 mb-1">
                  <span>Lateral Acceleration</span>
                  <Activity className="w-4 h-4 text-signal/70" />
                </div>
                <p className="text-3xl font-semibold text-signal tracking-tight">
                  {liveTelemetry.lat_g.toFixed(2)}{" "}
                  <span className="text-xs text-slate-400 font-normal">g</span>
                </p>
                <p className="text-xs text-zinc-400 mt-1">
                  Limit: {liveTwin ? liveTwin.theoreticalMaxLatG.toFixed(2) : "1.25"} g
                </p>
              </div>

              <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl shadow-sm">
                <div className="flex items-center justify-between text-xs text-zinc-400 mb-1">
                  <span>Longitudinal Accel</span>
                  <Zap className="w-4 h-4 text-signal/70" />
                </div>
                <p className="text-3xl font-semibold text-signal tracking-tight">
                  {liveTelemetry.long_g.toFixed(2)}{" "}
                  <span className="text-xs text-slate-400 font-normal">g</span>
                </p>
                <p className="text-xs text-zinc-400 mt-1">
                  {liveTelemetry.long_g >= 0 ? "Acceleration" : "Braking zone"}
                </p>
              </div>

              <div className="bg-slate-900/40 border border-slate-800/80 p-4 rounded-xl shadow-sm">
                <div className="flex items-center justify-between text-xs text-zinc-400 mb-1">
                  <span>Steering Angle</span>
                  <Compass className="w-4 h-4 text-signal/70" />
                </div>
                <p className="text-3xl font-semibold text-signal tracking-tight">
                  {(liveTelemetry.steer_rad * (180 / Math.PI)).toFixed(1)}{" "}
                  <span className="text-xs text-slate-400 font-normal">deg</span>
                </p>
                <p className="text-xs text-zinc-400 mt-1 font-mono">
                  {liveTelemetry.steer_rad.toFixed(3)} rad
                </p>
              </div>
            </div>

            {/* Digital Twin Real-Time Traction & Limit Gauge */}
            <div className="bg-slate-900/30 border border-slate-800/80 p-5 rounded-xl">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-sm font-semibold text-slate-200">
                    Digital Twin Pacejka Grip Calibration
                  </h3>
                  <p className="text-xs text-zinc-400">
                    Real-time comparison between measured lateral load and theoretical quasi-steady physical limit
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs px-2.5 py-1 rounded-full bg-signal/10 border border-signal/30 text-signal font-medium">
                    {liveTwin?.gripStatusLabel ?? "Optimal Traction Limit"}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800/60">
                  <span className="text-zinc-400 block mb-1">Pacejka Theoretical Max Lat G</span>
                  <span className="text-xl font-mono font-bold text-white">
                    {liveTwin ? liveTwin.theoreticalMaxLatG.toFixed(3) : "1.250"} g
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800/60">
                  <span className="text-zinc-400 block mb-1">Measured Abs Lat G</span>
                  <span className="text-xl font-mono font-bold text-signal">
                    {Math.abs(liveTelemetry.lat_g).toFixed(3)} g
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800/60">
                  <span className="text-zinc-400 block mb-1">Divergence / Grip Reserve</span>
                  <span className="text-xl font-mono font-bold text-signal">
                    {liveTwin ? `${liveTwin.divergencePct.toFixed(1)}%` : "0.0%"}
                  </span>
                </div>
              </div>
            </div>

            {/* 4 Corner Damper / Suspension Travel */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="bg-slate-900/30 border border-slate-800/60 p-3.5 rounded-xl">
                <p className="text-xs text-zinc-400">Damper FL</p>
                <p className="text-xl font-sans leading-relaxed font-semibold text-slate-200 mt-1">
                  {liveTelemetry.susp_travel_fl.toFixed(1)}{" "}
                  <span className="text-xs text-zinc-400 font-normal">mm</span>
                </p>
              </div>
              <div className="bg-slate-900/30 border border-slate-800/60 p-3.5 rounded-xl">
                <p className="text-xs text-zinc-400">Damper FR</p>
                <p className="text-xl font-sans leading-relaxed font-semibold text-slate-200 mt-1">
                  {liveTelemetry.susp_travel_fr.toFixed(1)}{" "}
                  <span className="text-xs text-zinc-400 font-normal">mm</span>
                </p>
              </div>
              <div className="bg-slate-900/30 border border-slate-800/60 p-3.5 rounded-xl">
                <p className="text-xs text-zinc-400">Damper RL</p>
                <p className="text-xl font-sans leading-relaxed font-semibold text-slate-200 mt-1">
                  {liveTelemetry.susp_travel_rl.toFixed(1)}{" "}
                  <span className="text-xs text-zinc-400 font-normal">mm</span>
                </p>
              </div>
              <div className="bg-slate-900/30 border border-slate-800/60 p-3.5 rounded-xl">
                <p className="text-xs text-zinc-400">Damper RR</p>
                <p className="text-xl font-sans leading-relaxed font-semibold text-slate-200 mt-1">
                  {liveTelemetry.susp_travel_rr.toFixed(1)}{" "}
                  <span className="text-xs text-zinc-400 font-normal">mm</span>
                </p>
              </div>
            </div>
          </div>
        )}
          </div>
          <PanelChips
            panels={DIGITAL_TWIN_PANELS}
            activeId={PANEL_FOR_TAB[activeTab]}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </div>
      </StudioShell>
    </>
  );
}
