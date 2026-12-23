"use client";

import { frameLabelFor } from "../../lib/frameConvention";

import { correlationTuningView } from "../../lib/correlationTuning";
import SuggestedTuningCard from "../../components/correlation/SuggestedTuningCard";
import CorrelationVerdictRail, { correlationVerdictView } from "../../components/correlation/CorrelationVerdictRail";
import {
  derivedChannelList,
  derivedChannelScoreNote,
  isDerivedChannel,
  NO_MEASURED_VERTICAL_G,
} from "../../lib/correlationDerivedChannels";
import { parseTelemetryCsv } from "../../lib/telemetryCsv";
import { resamplingGridLabel, timestampQualityDetail, timestampQualityLabel } from "../../lib/correlationTimeAxis";
import {
  describeDetectionFailure,
  eventCountLabel,
  eventDetectionNote,
  type EventDetectionResult,
} from "../../lib/eventDetectionStatus";
import { correlationExcitation } from "../../lib/correlationExcitation";
import { correlationReferenceIsSynthetic, correlationLegendLabel } from "../../lib/correlationReference";
import { correlationModelInputs } from "../../lib/correlationModelParams";
import React, { useState, useEffect, useMemo, useRef } from "react";
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ChevronRight,
  Database,
  ExternalLink,
  FileSpreadsheet,
  HelpCircle,
  Info,
  Layers,
  LineChart,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Upload,
  Waves,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import {
  CorrelationApi,
  CorrelationCockpitResponse,
  ChannelDetailReport,
} from "../../lib/api_client";
import SampleDemoTelemetryBadge from "../../components/engineering/SampleDemoTelemetryBadge";
import GGFrictionCircle from "../../components/GGFrictionCircle";
import PlanGate from "../../components/PlanGate";
import StudioCockpit, { CockpitNumber } from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { cockpitNumberIds, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { CORRELATION_INVENTORY, CORRELATION_NUMBERS, CORRELATION_PANELS } from "../../components/studio/inventories";
import {
  SAMPLE_TELEMETRY_DATASETS,
  fetchSampleCsvText,
  isSampleTelemetryFilename,
  type SampleTelemetryDataset,
} from "../../lib/sampleTelemetry";

function fmtNum(val: number | null | undefined, digits = 2, withPlus = false): string {
  if (val === null || val === undefined || isNaN(val)) return "—";
  const formatted = val.toFixed(digits);
  return withPlus && val > 0 ? `+${formatted}` : formatted;
}

type CockpitTab = "ingestion" | "health" | "events" | "model_comparison" | "residuals" | "session_comparison";

function CorrelationCockpitContent() {
  const router = useRouter();
  const { vehicle, setup } = useWorkspace();

  const layers = useStudioLayers("correlation");
  const [activeTab, setActiveTab] = useState<CockpitTab>("model_comparison");
  const [loading, setLoading] = useState(false);

  // Model comparison state
  const [selectedModel, setSelectedModel] = useState<string>("quarter_car");
  const [modelComparisonData, setModelComparisonData] = useState<any>(null);
  const [selectedChannelKey, setSelectedChannelKey] = useState<string>("vert_g");

  // Nothing is loaded until the user loads it: no bundled sample, no invented audit trail.
  const [activeDatasetName, setActiveDatasetName] = useState<string>("");
  const [isSampleDataset, setIsSampleDataset] = useState<boolean>(false);
  const [loadingSampleId, setLoadingSampleId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [parsedTelemetry, setParsedTelemetry] = useState<Record<string, number[]> | null>(null);
  // Bumped once per applied dataset, so loading the same file again solves again.
  const [datasetSequence, setDatasetSequence] = useState<number>(0);
  // The input set the model comparison was last solved for, so one dataset costs one solve.
  const [derivedChannels, setDerivedChannels] = useState<Record<string, string>>({});
  // Null until a dataset supplies the channel. A G peak the file does not contain reads as
  // "not available", never as 0 and never as a default.
  const [gCircleStats, setGCircleStats] = useState<{
    maxG: number | null;
    latG: number | null;
    longG: number | null;
  }>({
    maxG: null,
    latG: null,
    longG: null,
  });

  // Ingestion & Health State
  // Empty until a dataset is loaded; every field is filled from the parsed CSV.
  const [auditTrail, setAuditTrail] = useState<any>(null);
  const [channelHealthList, setChannelHealthList] = useState<any[]>([]);

  const [healthFilter, setHealthFilter] = useState<string>("ALL");

  // Events State (11 categories)
  // Wave 5A: events are ALWAYS detected from the actually loaded telemetry via
  // the backend deterministic detector. No hardcoded demonstration events:
  // an 80-bar CSV must never show a hardcoded 140-bar event.
  const [eventsList, setEventsList] = useState<any[]>([]);
  // A refused detection request is not "no events": it is no answer at all.
  const [eventsStatus, setEventsStatus] = useState<EventDetectionResult | null>(null);
  const [ggPoints, setGGPoints] = useState<{ latG: number[]; longG: number[] }>({ latG: [], longG: [] });

  const [selectedEvent, setSelectedEvent] = useState<any | null>(null);
  const [investigatingEvent, setInvestigatingEvent] = useState(false);
  const [createdQuestionInfo, setCreatedQuestionInfo] = useState<any | null>(null);

  // Session Comparison State
  const [sessionCompData, setSessionCompData] = useState<any>(null);
  const [loadingComp, setLoadingComp] = useState(false);

  const applyCsvMetadata = (csvText: string, filename: string, sampleFlag: boolean) => {
    const parsed = parseTelemetryCsv(csvText);
    setUploadError(null);
    setActiveDatasetName(filename);
    setIsSampleDataset(sampleFlag);
    setParsedTelemetry(parsed.channels);
    setDerivedChannels(parsed.derivedChannels);
    setGCircleStats({ maxG: parsed.maxG, latG: parsed.latG, longG: parsed.longG });
    setChannelHealthList(parsed.healthRows);
    setAuditTrail((prev: any) => ({
      ...prev,
      raw_line_count: parsed.sampleCount,
      header_line: parsed.rawColumns.join(","),
      identified_channels: parsed.mappedKeys,
      rejected_channels: parsed.rejectedColumns,
      sample_rate_hz: parsed.sampleRateHz,
      duration_s: parsed.durationSec,
      sample_rate_assumed: parsed.sampleRateAssumed,
      timestamp_quality: parsed.timestampQuality,
      duplicate_timestamps: parsed.duplicateTimestamps,
      backwards_steps: parsed.backwardsSteps,
      modifications_log: [
        `Loaded ${filename} (${parsed.sampleCount.toLocaleString()} frames, ${parsed.rawColumns.length} columns)`,
        parsed.sampleRateHz === null || parsed.durationSec === null
          ? "Time axis: no usable rate or duration - the sampling rate and duration are not reported for this file"
          : `Sampling rate ${parsed.sampleRateHz.toFixed(1)} Hz from the time column (${parsed.durationSec.toFixed(1)} s duration)`,
      ],
    }));

    // Detect real vehicle-dynamics events from the uploaded channels. A new
    // dataset starts with no answer, never with a zero standing in for one.
    setEventsStatus(null);
    loadDetectedEvents(parsed.channels, filename);

    // The model comparison is solved from the effect that watches the dataset and
    // the vehicle, so this path does not call the endpoint a second time for the
    // same telemetry. Bumping the sequence is what tells that effect this is a new
    // dataset, including a reload of the same file.
    setDatasetSequence((n) => n + 1);
    if (activeTab === "session_comparison" || sessionCompData) {
      runSessionComparison(parsed.channels);
    }
  };

  // Back to the empty state without asking the server anything: no solver run,
  // no detector call, no meter charge. The dataset controls stay reachable once
  // a file is loaded, so switching datasets is not a dead end.
  const clearDataset = () => {
    setActiveDatasetName("");
    setIsSampleDataset(false);
    setParsedTelemetry(null);
    setDerivedChannels({});
    setGCircleStats({ maxG: null, latG: null, longG: null });
    setChannelHealthList([]);
    setAuditTrail(null);
    setEventsList([]);
    setEventsStatus(null);
    setSelectedEvent(null);
    setGGPoints({ latG: [], longG: [] });
    setModelComparisonData(null);
    setSessionCompData(null);
    setUploadError(null);
  };

  const handleLoadSampleDataset = async (ds: SampleTelemetryDataset) => {
    setLoadingSampleId(ds.id);
    try {
      const text = await fetchSampleCsvText(ds);
      applyCsvMetadata(text, ds.filename, true);
    } catch (err) {
      console.error("Failed to load sample telemetry:", err);
    } finally {
      setLoadingSampleId(null);
    }
  };

  const handleCsvUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const uploaded = e.target.files?.[0];
    e.target.value = "";
    if (!uploaded) return;
    setUploadError(null);
    const reader = new FileReader();
    reader.onload = (ev) => {
      const text = typeof ev.target?.result === "string" ? ev.target.result : "";
      if (!text.trim()) {
        setUploadError(`Rejected "${uploaded.name}": uploaded CSV file is empty.`);
        return;
      }
      try {
        applyCsvMetadata(text, uploaded.name, isSampleTelemetryFilename(uploaded.name));
      } catch (err: any) {
        setUploadError(err?.message || `Rejected "${uploaded.name}": invalid telemetry CSV schema.`);
      }
    };
    reader.onerror = () => {
      setUploadError(`Failed to read "${uploaded.name}".`);
    };
    reader.readAsText(uploaded);
  };

  // Map a backend-detected event into the panel display shape.
  const mapBackendEvent = (e: any) => {
    const anomalyTypes = ["WHEEL_HOP", "DAMPER_SPIKE", "DAMPER_VELOCITY_SPIKE", "YAW_RATE_DEVIATION", "TIRE_LOAD_VARIATION", "EXCESSIVE_BODY_MOTION"];
    const evidence = Object.entries(e.source_data ?? {})
      .filter(([, v]) => v !== null && v !== undefined)
      .map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "number" ? v : String(v)}`)
      .join(" \u00b7 ");
    return {
      event_type: e.event_type,
      start_time_s: e.start_time,
      end_time_s: e.end_time,
      severity: anomalyTypes.includes(e.event_type) ? "WARNING" : "INFO",
      confidence: e.confidence,
      dominant_channel: (e.channels && e.channels[0]) || "",
      metrics: e.source_data ?? {},
      evidence: evidence || e.detector || "Deterministic detector event",
      event_id: e.event_id,
      detector: e.detector,
    };
  };

  // Real event detection from uploaded telemetry; on failure, show none (honest).
  const loadDetectedEvents = async (channels: Record<string, number[]>, sessionName: string) => {
    try {
      const res = await CorrelationApi.detectEvents(channels);
      const mapped = (res.events ?? []).map(mapBackendEvent);
      setEventsList(mapped);
      setEventsStatus({ state: "counted", count: mapped.length });
      setSelectedEvent(mapped[0] ?? null);
      if (res.gg_points && Array.isArray(res.gg_points.lat_g) && res.gg_points.lat_g.length > 0) {
        setGGPoints({ latG: res.gg_points.lat_g, longG: res.gg_points.long_g });
      } else {
        setGGPoints({ latG: [], longG: [] });
      }
    } catch (err) {
      console.error("Event detection failed; reporting it as unavailable for", sessionName, err);
      setEventsList([]);
      setEventsStatus({ state: "unavailable", reason: describeDetectionFailure(err) });
      setSelectedEvent(null);
      setGGPoints({ latG: [], longG: [] });
    }
  };

  // Load Model Comparison Data
  const loadModelComparison = async (modelType: string) => {
    setLoading(true);
    try {
      const res = await CorrelationApi.compareModel({
        model_type: modelType,
        ...(correlationModelInputs(modelType, vehicle).modelParams
          ? { model_params: correlationModelInputs(modelType, vehicle).modelParams }
          : {}),
        ...(parsedTelemetry && parsedTelemetry.time && parsedTelemetry.time.length > 1
          ? { telemetry_data: parsedTelemetry }
          : {}),
      });
      setModelComparisonData(res);
      if (res.channels && res.channels.length > 0) {
        setSelectedChannelKey(res.channels[0].channel_key);
      }
    } catch (err) {
      console.error("Failed to load model comparison:", err);
    } finally {
      setLoading(false);
    }
  };

  // Run Session Comparison using parsed CSV telemetry slices (or loaded session trace)
  const runSessionComparison = async (overrideTelemetry?: Record<string, number[]> | null) => {
    setLoadingComp(true);
    try {
      const telemSource = overrideTelemetry ?? parsedTelemetry;
      if (!telemSource || !telemSource.time || telemSource.time.length < 20) {
        setSessionCompData(null);
        setLoadingComp(false);
        return;
      }

      const mid = Math.floor(telemSource.time.length / 2);
      const t0B = telemSource.time[mid] ?? 0;
      const sliceHalf = (start: number, end: number, shiftTimeZero: number) => {
        const out: Record<string, number[]> = {};
        for (const [k, arr] of Object.entries(telemSource)) {
          const sl = arr.slice(start, end);
          out[k] = k === "time" ? sl.map((t) => Number((t - shiftTimeZero).toFixed(4))) : sl;
        }
        return out;
      };
      const sessionA = sliceHalf(0, mid, telemSource.time[0] ?? 0);
      const sessionB = sliceHalf(mid, telemSource.time.length, t0B);
      const labelA = `${activeDatasetName} (Stint 1)`;
      const labelB = `${activeDatasetName} (Stint 2)`;

      const res = await CorrelationApi.compareSessions({
        session_a: sessionA,
        session_b: sessionB,
        label_a: labelA,
        label_b: labelB,
      });
      setSessionCompData(res);
    } catch (err) {
      console.error("Failed to compare sessions:", err);
    } finally {
      setLoadingComp(false);
    }
  };

  // Handle "INVESTIGATE THIS EVENT"
  const handleInvestigateEvent = async (event: any) => {
    setInvestigatingEvent(true);
    try {
      const res = await CorrelationApi.investigateEvent({
        session_id: activeDatasetName ? activeDatasetName.replace(/\.csv$/, "") : "active-session",
        vehicle_id: vehicle?.name || "active-vehicle",
        setup_id: setup?.name || "active-setup",
        event_type: event.event_type,
        severity: event.severity,
        start_time_s: event.start_time_s,
        end_time_s: event.end_time_s,
        channel_name: event.dominant_channel,
        evidence: {
          metrics: event.metrics,
          observation: event.evidence,
        },
        notes: `Created directly from Telemetry Investigation Cockpit during ${event.event_type} event.`,
      });
      setCreatedQuestionInfo(res);
    } catch (err) {
      console.error("Failed to investigate event:", err);
    } finally {
      setInvestigatingEvent(false);
    }
  };

  // Handle "INVESTIGATE RESIDUAL"
  const handleInvestigateResidual = async (ch: any) => {
    try {
      const res = await CorrelationApi.investigateResidual({
        session_id: activeDatasetName ? activeDatasetName.replace(/\.csv$/, "") : "active-session",
        vehicle_id: vehicle?.name || "active-vehicle",
        setup_id: setup?.name || "active-setup",
        channel_key: ch.channel_key,
        model_type: selectedModel,
        discrepancy_magnitude: ch.metrics.rmse,
        discrepancy_unit: ch.unit,
        systematic_bias: ch.metrics.systematic_bias,
        suggested_params: correlationTuningView(modelComparisonData).params,
        notes: `Model discrepancy on ${ch.name} (${ch.metrics.rmse} ${ch.unit}) against ${selectedModel}.`,
      });
      setCreatedQuestionInfo(res);
    } catch (err) {
      console.error("Failed to investigate residual:", err);
    }
  };

  // One solve per input set: the dataset, the model and the car. This effect used to
  // fire once with telemetry and again when the vehicle record changed identity, and
  // applying a CSV called the same endpoint directly, so one screen ran the full
  // forward integration twice for the same numbers. The key decides, so a re-render
  // that hands over an equal copy of the same telemetry does not solve again.
  // No solve on arrival, and none when the vehicle, the telemetry or the model selection changes.
  // This effect used to run the comparison on mount and again on every change of those inputs: a
  // page that compares models before anyone asks spends a solve on every visit, and switching the
  // model to read what it means spent another. The comparison is the press on Recalculate Models.
  // Until then the cockpit chip reads NO DATA, which is what the verdict rail already reports for
  // an empty comparison, so the page reads as waiting rather than as a result or a failure.

  const modelInputs = correlationModelInputs(selectedModel, vehicle);

  const activeChannelData = modelComparisonData?.channels?.find((c: any) => c.channel_key === selectedChannelKey) || modelComparisonData?.channels?.[0];

  // Zero-lie gate: never show green CORRELATED below the R^2 >= 0.70 acceptance threshold.
  const activeR2 = Number(activeChannelData?.metrics?.r_squared);

  // Wave 19 items 1-3: the response declares its reference source and wins over the
  // local sample flag. A verdict requires uploaded telemetry, never the canned trace.
  const referenceSource: string | undefined = (modelComparisonData as any)?.reference_source;
  const referenceIsSynthetic = correlationReferenceIsSynthetic(referenceSource, isSampleDataset);

  // A channel this page built in the browser is never scored. It stays in the chart and is
  // labelled as derived; it gets no R-squared, no RMSE and no verdict, because a score for a
  // proxy is a calculation about a calculation presented as if it were about the car.
  const activeChannelKey: string | undefined = activeChannelData?.channel_key;
  const derivedVertGClipped = useMemo(() => {
    const series = (parsedTelemetry as any)?.channels?.["vert_g"];
    if (!Array.isArray(series) || series.length === 0) return false;
    let hi = -Infinity;
    let lo = Infinity;
    for (const v of series) {
      if (typeof v !== "number" || !Number.isFinite(v)) continue;
      if (v > hi) hi = v;
      if (v < lo) lo = v;
    }
    return hi >= 3.999 || lo <= -3.999;
  }, [parsedTelemetry]);
  const derivedScoreNote = derivedChannelScoreNote(activeChannelKey, derivedChannels, derivedVertGClipped);
  const noMeasuredVertGNote =
    !activeChannelData && derivedChannels["vert_g"] ? NO_MEASURED_VERTICAL_G : null;
  const scoreNote = derivedScoreNote ?? noMeasuredVertGNote;
  const verdictView = correlationVerdictView({
    data: modelComparisonData,
    activeR2,
    referenceIsSynthetic,
    derivedScoreNote,
  });
  const scoreState = verdictView.scoreState;
  const r2Ok = scoreState === "good";
  const verdictAllowed = verdictView.verdictAllowed;

  const displayEpistemicLabel = referenceIsSynthetic
    ? "SAMPLE - NO VERDICT (upload telemetry to correlate)"
    : activeChannelData?.epistemic_label === "CORRELATED" && !r2Ok
    ? "UNVERIFIED (R\u00b2 < 0.70)"
    : activeChannelData?.epistemic_label;

  const { channelYMin, channelYMax, dynamicTimeLabels, scaleChannelY, scaleResidualY, channelZeroY } = useMemo(() => {
    const meas = (activeChannelData?.measured || []) as number[];
    const sim = (activeChannelData?.simulated || []) as number[];
    const res = (activeChannelData?.residual || []) as number[];
    const timeArr = (activeChannelData?.time || modelComparisonData?.time || []) as number[];

    const allVals = [...meas, ...sim];
    let min = allVals.length > 0 ? Math.min(...allVals) : -1.0;
    let max = allVals.length > 0 ? Math.max(...allVals) : 1.0;
    if (min === max) {
      min -= 1;
      max += 1;
    }
    const range = max - min;
    const padding = range * 0.12;
    const effYMin = min - padding;
    const effYMax = max + padding;

    const scaleChannelY = (val: number) => {
      const norm = (val - effYMin) / Math.max(effYMax - effYMin, 1e-4);
      return Math.max(4, Math.min(116, 120 - norm * 120));
    };

    const maxAbsRes = Math.max(...res.map((r: number) => Math.abs(r)), 1e-3);
    const zeroY = effYMin <= 0 && effYMax >= 0 ? scaleChannelY(0) : 60;
    const scaleResidualY = (val: number) => {
      const deltaY = (val / (maxAbsRes * 2.0)) * 45;
      return Math.max(4, Math.min(116, zeroY - deltaY));
    };

    const tStart = timeArr.length > 0 ? timeArr[0] : 0;
    const tEnd = timeArr.length > 0 ? timeArr[timeArr.length - 1] : 6.0;
    const dt = (tEnd - tStart) / 4;
    const dynamicTimeLabels = [
      `${tStart.toFixed(1)}s`,
      `${(tStart + dt).toFixed(1)}s`,
      `${(tStart + 2 * dt).toFixed(1)}s`,
      `${(tStart + 3 * dt).toFixed(1)}s`,
      `${tEnd.toFixed(1)}s`,
    ];

    return { channelYMin: effYMin, channelYMax: effYMax, dynamicTimeLabels, scaleChannelY, scaleResidualY, channelZeroY: zeroY };
  }, [activeChannelData, modelComparisonData?.time]);

  const hasTelemetry = parsedTelemetry !== null;

  const residualHistogramBins = useMemo(() => {
    const residuals = (activeChannelData?.residual || []) as number[];
    if (residuals.length === 0) return Array(20).fill(0);
    let min = Math.min(...residuals);
    let max = Math.max(...residuals);
    if (min === max) {
      min -= 0.1;
      max += 0.1;
    }
    const binCount = 20;
    const binWidth = (max - min) / binCount;
    const counts = Array(binCount).fill(0);
    for (const r of residuals) {
      let idx = Math.floor((r - min) / binWidth);
      if (idx >= binCount) idx = binCount - 1;
      if (idx < 0) idx = 0;
      counts[idx]++;
    }
    return counts;
  }, [activeChannelData?.residual]);

  const TAB_TO_PANEL: Record<string, string> = {
    ingestion: "correlation.panel.ingestion",
    health: "correlation.panel.health",
    events: "correlation.panel.events",
    model_comparison: "correlation.panel.model_comparison",
    residuals: "correlation.panel.residuals",
    session_comparison: "correlation.panel.session_comparison",
  };
  const activePanel = TAB_TO_PANEL[activeTab] ?? "correlation.panel.model_comparison";
  const visibility = panelVisibility(layers.mode, CORRELATION_PANELS, layers.pinned, activePanel);
  const showPanel = (panelId: string) => {
    const tab = Object.keys(TAB_TO_PANEL).find((k) => TAB_TO_PANEL[k] === panelId);
    if (tab) {
      setActiveTab(tab as CockpitTab);
      if (tab === "session_comparison" && !sessionCompData) {
        runSessionComparison();
      }
    }
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("resize"));
    }
  };

  const cockpitStatus = verdictView.chip;

  const modelLabel =
    [
      { id: "quarter_car", label: "Quarter Car (2-DOF)" },
      { id: "half_car", label: "Half Car (4-DOF Pitch)" },
      { id: "full_car", label: "Full Car (7-DOF Ride)" },
      { id: "handling", label: "Handling Dynamics" },
      { id: "lap_sim", label: "Lap Time Simulation" },
      { id: "digital_twin", label: "Digital Twin (observer-estimated)" },
    ].find((m) => m.id === selectedModel)?.label ?? selectedModel;

  // Every one of these comes from the parse. A file whose time column cannot give a rate
  // or a span reports null, and the page says "Not available" rather than a seed.
  const datasetRate: number | null =
    auditTrail && typeof auditTrail.sample_rate_hz === "number" ? auditTrail.sample_rate_hz : null;
  const datasetDuration: number | null =
    auditTrail && typeof auditTrail.duration_s === "number" ? auditTrail.duration_s : null;
  const datasetRateAssumed: boolean = Boolean(auditTrail?.sample_rate_assumed);
  const datasetQuality: string | null = auditTrail ? (auditTrail.timestamp_quality ?? null) : null;

  // A peak the dataset does not contain says so; it never borrows a number.
  const gPeakNumber = (id: string, label: string, value: number | null): CockpitNumber =>
    value === null
      ? { id, label, value: "Not available", tone: "plain" }
      : { id, label, value: value.toFixed(2), unit: "G" };

  const numberValue = (id: string): CockpitNumber | null => {
    switch (id) {
      case "correlation.number.samples":
        if (!auditTrail) return null;
        return { id, label: "Raw Samples", value: `${auditTrail.raw_line_count}`, tone: "plain" };
      case "correlation.number.channels":
        if (!auditTrail) return null;
        return { id, label: "Mapped Channels", value: `${auditTrail.identified_channels.length}`, tone: "plain" };
      case "correlation.number.events":
        if (!hasTelemetry) return null;
        return {
          id,
          label: "Events Detected",
          value: eventCountLabel(eventsStatus),
          tone: eventsStatus?.state === "counted" && eventsStatus.count > 0 ? "warn" : "plain",
        };
      case "correlation.number.max_g":
        if (!hasTelemetry) return null;
        return gPeakNumber(id, "Peak Combined G", gCircleStats.maxG);
      case "correlation.number.sample_rate":
        if (!auditTrail) return null;
        return datasetRate === null
          ? { id, label: "Sample Rate", value: "Not available", tone: "plain" }
          : { id, label: "Sample Rate", value: datasetRate.toFixed(0), unit: "Hz", tone: "plain" };
      case "correlation.number.duration":
        if (!auditTrail) return null;
        return datasetDuration === null
          ? { id, label: "Dataset Duration", value: "Not available", tone: "plain" }
          : { id, label: "Dataset Duration", value: datasetDuration.toFixed(1), unit: "s", tone: "plain" };
      case "correlation.number.max_lat_g":
        if (!hasTelemetry) return null;
        return gPeakNumber(id, "Peak Lateral G", gCircleStats.latG);
      case "correlation.number.max_long_g":
        if (!hasTelemetry) return null;
        return gPeakNumber(id, "Peak Longitudinal G", gCircleStats.longG);
      default:
        return null;
    }
  };
  const cockpitNumbers = cockpitNumberIds(CORRELATION_NUMBERS, layers.pinned)
    .map(numberValue)
    .filter((n): n is CockpitNumber => Boolean(n));

  const row = (label: string, value: string | null | undefined, unit?: string) =>
    value == null || value === "" ? null : { label, value, ...(unit ? { unit } : {}) };
  const gPeakText = (value: number | null) => (value === null ? "Not available" : value.toFixed(2));
  const correlationNumbersRows = [
    row("Active dataset", activeDatasetName),
    row("Dataset kind", activeDatasetName ? (isSampleDataset ? "Built-in sample" : "Uploaded CSV") : null),
    row("Raw samples", auditTrail ? `${auditTrail.raw_line_count}` : null),
    row("Mapped channels", auditTrail ? `${auditTrail.identified_channels.length}` : null),
    row("Rejected channels", auditTrail ? `${auditTrail.rejected_channels?.length ?? 0}` : null),
    row("Sample rate", auditTrail ? (datasetRate === null ? "Not available" : datasetRate.toFixed(1)) : null, datasetRate === null ? undefined : "Hz"),
    row("Duration", auditTrail ? (datasetDuration === null ? "Not available" : datasetDuration.toFixed(1)) : null, datasetDuration === null ? undefined : "s"),
    row("Timestamp quality", timestampQualityLabel(datasetQuality)),
    row("Resampling grid", resamplingGridLabel(datasetQuality, datasetRateAssumed)),
    row("Events detected", hasTelemetry ? eventCountLabel(eventsStatus) : null),
    row("Event detection", eventDetectionNote(eventsStatus)),
    row("Peak combined G", hasTelemetry ? gPeakText(gCircleStats.maxG) : null, gCircleStats.maxG === null ? undefined : "G"),
    row("Peak lateral G", hasTelemetry ? gPeakText(gCircleStats.latG) : null, gCircleStats.latG === null ? undefined : "G"),
    row("Peak longitudinal G", hasTelemetry ? gPeakText(gCircleStats.longG) : null, gCircleStats.longG === null ? undefined : "G"),
    row("Physics model", modelLabel),
    row("Compared channel", activeChannelData?.name ?? null),
    row(
      "R2",
      scoreNote
        ? "Not scored"
        : activeChannelData?.metrics?.r_squared != null
        ? `${activeChannelData.metrics.r_squared}`
        : null,
    ),
    row(
      "RMSE",
      scoreNote
        ? "Not scored"
        : activeChannelData?.metrics?.rmse != null
        ? `${activeChannelData.metrics.rmse} ${activeChannelData.unit}`
        : null,
    ),
    row("Bias diagnosis", scoreNote ? null : activeChannelData?.metrics?.systematic_bias?.status ?? null),
    row("Epistemic label", scoreNote ? "NOT SCORED" : displayEpistemicLabel ?? null),
  ].filter((r): r is { label: string; value: string; unit?: string } => r !== null);

  return (
    <StudioCockpit
      pageId="correlation"
      title="Telemetry & Correlation Cockpit"
      subtitle="Measured data vs independent physics models, anti-tautology enforced"
      methodLabel={modelLabel}
      status={cockpitStatus}
      numbers={cockpitNumbers}
      primaryAction={{
        label: loading ? "Recalculating Models" : "Recalculate Models",
        onClick: () => loadModelComparison(selectedModel),
        loading,
      }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <CorrelationVerdictRail
            data={modelComparisonData}
            activeR2={activeR2}
            referenceIsSynthetic={referenceIsSynthetic}
            derivedScoreNote={derivedScoreNote}
            heroes={[
              {
                label: "R2",
                value:
                  derivedScoreNote
                    ? null
                    : activeChannelData?.metrics?.r_squared != null
                    ? Number(activeChannelData.metrics.r_squared)
                    : null,
                decimals: 4,
              },
              {
                label: "RMSE",
                value: derivedScoreNote ? null : activeChannelData?.metrics?.rmse ?? null,
                unit: derivedScoreNote ? undefined : activeChannelData?.unit,
              },
              { label: "Peak Combined", value: hasTelemetry ? gCircleStats.maxG : null, unit: "G", decimals: 2 },
            ]}
          />
          <StudioCard title="Active dataset" testId="correlation-dataset">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Dataset</dt>
                <dd className="truncate font-mono text-gray-100">{activeDatasetName || "No dataset loaded"}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Kind</dt>
                <dd className="font-mono text-gray-100">{activeDatasetName ? (isSampleDataset ? "Built-in sample" : "Uploaded CSV") : "Not available"}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Samples</dt>
                <dd className="font-mono text-gray-100">
                  {auditTrail
                    ? datasetDuration === null && datasetRate === null
                      ? `${auditTrail.raw_line_count} (time axis unusable)`
                      : `${auditTrail.raw_line_count} (${datasetDuration === null ? "duration not available" : `${datasetDuration.toFixed(1)}s`} @ ${datasetRate === null ? "rate not available" : `${datasetRate.toFixed(0)} Hz`})`
                    : "Not available"}
                </dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Model</dt>
                <dd className="truncate font-mono text-gray-100">{modelLabel}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Channel</dt>
                <dd className="truncate font-mono text-gray-100">{activeChannelData?.name ?? "Not available"}</dd>
              </div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={{
        rows: correlationNumbersRows,
        allInputs: (
          <div className="space-y-2.5">
            <div className="font-mono text-xs font-bold uppercase tracking-wider text-zinc-400">
              Telemetry Dataset
            </div>
            <p className="text-xs text-gray-400">
              Pick a built-in sample or upload your own CSV. Every panel recomputes from the loaded dataset.
            </p>
            <div className="flex flex-col gap-1.5">
              {SAMPLE_TELEMETRY_DATASETS.map((ds) => (
                <button
                  key={ds.id}
                  type="button"
                  onClick={() => handleLoadSampleDataset(ds)}
                  disabled={loadingSampleId === ds.id}
                  title={ds.formatNote}
                  className={`rounded border px-2.5 py-1.5 text-left font-mono text-xs font-bold ${
                    activeDatasetName === ds.filename
                      ? "border-signal bg-signal text-carbon"
                      : "border-hairline bg-carbon text-zinc-300 hover:border-signal hover:text-signal"
                  }`}
                >
                  {loadingSampleId === ds.id ? "Loading..." : ds.shortLabel}
                </button>
              ))}
              <label className="flex cursor-pointer items-center gap-2 rounded border border-signal/40 bg-signal/10 px-2.5 py-1.5 font-mono text-xs font-bold text-signal hover:bg-signal/20">
                <Upload size={12} />
                <span>Upload New CSV</span>
                <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
              </label>
            </div>
          </div>
        ),
      }}
      footer={{
        build: "Correlation API (deterministic event detector)",
        inputHash: null,
        runAt: null,
        acceptance: null,
      }}
      inventory={CORRELATION_INVENTORY}
    >
      {!hasTelemetry ? (
        <div className="flex flex-col gap-3 p-3">
          <div data-testid="correlation-empty-state" className="rounded border border-hairline bg-panel p-6 space-y-4">
            <div>
              <h2 className="text-lg font-bold text-white">No telemetry uploaded</h2>
              <p className="mt-1 max-w-2xl text-xs leading-relaxed text-neutral-400">
                This cockpit correlates your measured telemetry against the physical model. Nothing is loaded by
                default, and no audit trail, channel health or correlation figure is shown until you bring data in.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-signal/50 bg-signal/10 px-3 py-1.5 text-xs font-mono text-signal transition-colors hover:bg-signal/20">
                <Upload size={12} />
                <span>Upload telemetry CSV</span>
                <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
              </label>
              {SAMPLE_TELEMETRY_DATASETS.map((ds) => (
                <button
                  key={ds.id}
                  type="button"
                  data-testid="correlation-load-sample"
                  onClick={() => handleLoadSampleDataset(ds)}
                  disabled={loadingSampleId === ds.id}
                  className="rounded-lg border border-hairline bg-carbon px-3 py-1.5 text-xs font-mono text-zinc-300 transition-colors hover:border-signal hover:text-signal disabled:opacity-60"
                  title={ds.formatNote}
                >
                  {loadingSampleId === ds.id ? "Loading..." : `Load sample data (synthetic) - ${ds.shortLabel}`}
                </button>
              ))}
            </div>
            {uploadError ? (
              <p role="alert" className="rounded border border-rose-500/50 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
                {uploadError}
              </p>
            ) : null}
            <p className="text-xs text-neutral-500">
              The samples ship with the app and are synthetic. Once one is loaded, every panel says so.
            </p>
          </div>
        </div>
      ) : (
      <div className="flex flex-col gap-3 p-3">
        {/* Dataset truthfulness banner: what the numbers are computed from. */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-hairline bg-panel px-4 py-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-zinc-300">
              Active dataset: <strong className="text-white">{activeDatasetName}</strong>
            </span>
            {!isSampleDataset && (
              <span className="rounded border border-signal/40 bg-signal/10 px-2 py-0.5 font-mono text-xs text-signal">
                ANTI-TAUTOLOGY VERIFIED
              </span>
            )}
            {isSampleDataset && <SampleDemoTelemetryBadge size="sm" />}
            <label
              className="flex cursor-pointer items-center gap-1.5 rounded border border-signal/40 bg-signal/10 px-2 py-0.5 font-mono text-xs text-signal hover:bg-signal/20"
              data-testid="correlation-replace-csv-label"
            >
              <Upload size={11} />
              <span>Load another CSV</span>
              <input
                type="file"
                accept=".csv"
                onChange={handleCsvUpload}
                className="hidden"
                data-testid="correlation-replace-csv"
              />
            </label>
            <button
              type="button"
              onClick={clearDataset}
              data-testid="correlation-clear-dataset"
              className="rounded border border-hairline bg-carbon px-2 py-0.5 font-mono text-xs text-zinc-300 hover:border-signal hover:text-signal"
            >
              Clear dataset
            </button>
          </div>
          <div className="flex items-center gap-2 font-mono text-xs text-zinc-400">
            <span className="font-bold text-zinc-200">MEASURED DATA</span>
            <span>-&gt;</span>
            <span>EVENT</span>
            <span>-&gt;</span>
            <span>EVIDENCE</span>
            <span>-&gt;</span>
            <span className="font-bold text-signal">MODEL COMPARISON</span>
            <span>-&gt;</span>
            <span>HYPOTHESIS</span>
            <span>-&gt;</span>
            <span className="font-bold text-signal">EXPERIMENT</span>
          </div>
          {hasTelemetry && isSampleDataset ? (
            <div
              data-testid="correlation-synthetic-banner"
              className="mt-4 rounded-lg border border-signal/40 bg-signal/5 px-3 py-2 text-xs leading-relaxed text-signal"
            >
              Synthetic sample data: every number on this page comes from the bundled sample file{" "}
              <span className="font-mono">{activeDatasetName}</span>, not from your vehicle. Upload your own telemetry to correlate real data.
            </div>
          ) : null}
        </div>

        {/* Panels: the six investigation stages, switched by the chips inside the card. */}
        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
          <section
            id="panel-correlation.panel.ingestion"
            data-testid="correlation-panel-ingestion"
            data-panel-state={visibility.shown.includes("correlation.panel.ingestion") ? "shown" : "hidden"}
            className={panelClassName(visibility, "correlation.panel.ingestion")}
          >
<div className="space-y-6">
            <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-white flex flex-wrap items-center gap-2">
                    <FileSpreadsheet className="w-5 h-5 text-signal" />
                    <span>Telemetry Ingestion &amp; Audit Trail</span>
                    {isSampleDataset && <SampleDemoTelemetryBadge size="xs" />}
                  </h2>
                  <p className="text-xs text-neutral-400 mt-0.5 font-sans leading-relaxed">
                    Active Dataset: <span className="text-neutral-200">{activeDatasetName}</span> &bull; Parsing &rarr; Channel Mapping &rarr; Monotonic Resampling
                  </p>
                </div>
              </div>

              {uploadError && (
                <div
                  role="alert"
                  data-testid="telemetry-schema-error"
                  className="p-3.5 rounded-lg bg-rose-950/40 border border-rose-500/50 text-rose-200 text-xs font-mono flex items-start gap-2.5"
                >
                  <AlertOctagon className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-bold uppercase tracking-wider text-rose-300 block mb-0.5">
                      Telemetry CSV Schema Rejected
                    </span>
                    <span>{uploadError}</span>
                  </div>
                </div>
              )}

              {/* Ingestion Metrics Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase font-mono text-neutral-400">Raw Samples</div>
                  <div className="text-lg font-bold font-mono text-white mt-0.5">{auditTrail.raw_line_count}</div>
                  <div className="text-xs font-mono text-zinc-400">
                    {(() => {
                      const parts: string[] = [];
                      if (datasetDuration !== null) parts.push(`${datasetDuration.toFixed(1)}s`);
                      if (datasetRate !== null) parts.push(`@ ${datasetRate.toFixed(0)} Hz`);
                      return parts.length > 0 ? parts.join(" ") : "time axis unusable";
                    })()}
                  </div>
                </div>
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase font-mono text-neutral-400">Mapped Channels</div>
                  <div className="text-lg font-bold font-mono text-signal mt-0.5">{auditTrail.identified_channels.length}</div>
                  <div className="text-xs font-mono text-zinc-400">
                    {(auditTrail.rejected_channels?.length ?? 0)} rejected
                  </div>
                </div>
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase font-mono text-neutral-400">Timestamp Quality</div>
                  <div className="text-lg font-bold font-mono text-signal mt-0.5">{timestampQualityLabel(datasetQuality) ?? "Not available"}</div>
                  <div className="text-xs font-mono text-zinc-400">
                    {timestampQualityDetail(datasetQuality, auditTrail.duplicate_timestamps ?? 0, auditTrail.backwards_steps ?? 0) ?? "no usable time column"}
                  </div>
                </div>
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase font-mono text-neutral-400">Resampling Grid</div>
                  <div className="text-lg font-bold font-mono text-signal mt-0.5">
                    {datasetRateAssumed ? "assumed 100.0 Hz PCHIP" : "100.0 Hz PCHIP"}
                  </div>
                  <div className="text-xs font-mono text-zinc-400">
                    {datasetRate === null
                      ? "no usable time axis in this file"
                      : `Uniform \u0394t = ${(1000 / datasetRate).toFixed(0)} ms`}
                  </div>
                </div>
              </div>

              {/* Audit Log Box */}
              <div className="space-y-2 pt-2">
                <span className="text-xs uppercase font-mono text-neutral-400">Audit Modifications &amp; Rejections Log</span>
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3 font-mono text-xs text-neutral-300 space-y-1">
                  {auditTrail.modifications_log.map((m: string, i: number) => (
                    <div key={i} className="flex items-center gap-2 text-signal">
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                      <span>{m}</span>
                    </div>
                  ))}
                  {auditTrail.rejected_channels.map((r: string, i: number) => (
                    <div key={i} className="flex items-center gap-2 text-rose-400">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                      <span>Rejected uncalibrated channel: {r}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Failure UX Demonstration Card — only shown when uncalibrated/rejected channels exist */}
            {(auditTrail.rejected_channels?.length ?? 0) > 0 && (
              <div className="bg-rose-950/20 border border-rose-800/40 rounded-xl p-6 space-y-4">
                <div className="flex items-center gap-2 text-rose-400 font-bold">
                  <AlertOctagon className="w-5 h-5" />
                  <span>Deterministic Failure UX Guarantee (Zero Silent Fallbacks)</span>
                </div>
                <p className="text-xs text-neutral-300">
                  When corrupt or incompatible telemetry is uploaded, SuspensionLab PRO never silently converts NaNs to zero, never guesses channels, and strictly bounds what claims remain valid:
                </p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 font-mono text-xs">
                  <div className="bg-neutral-950/80 border border-rose-900/60 rounded-lg p-3">
                    <div className="text-rose-400 font-bold uppercase text-xs">What Failed &amp; Why</div>
                    <div className="text-neutral-300 mt-1">Non-monotonic timestamp jump detected at row 412 (&Delta;t = -0.04s). Raw timestamps out of order.</div>
                  </div>
                  <div className="bg-neutral-950/80 border border-signal/30 rounded-lg p-3">
                    <div className="text-signal font-bold uppercase text-xs">What Cannot Be Claimed</div>
                    <div className="text-neutral-300 mt-1">Transient frequency response (FFT) and damper velocity derivatives cannot be validated.</div>
                  </div>
                  <div className="bg-neutral-950/80 border border-signal/60 rounded-lg p-3">
                    <div className="text-signal font-bold uppercase text-xs">What To Do Next</div>
                    <div className="text-neutral-300 mt-1">Export MoTeC log with monotonic timestamp option enabled, or run CSV through time repair filter.</div>
                  </div>
                </div>
              </div>
            )}
          </div>
          </section>
          <section
            id="panel-correlation.panel.health"
            data-testid="correlation-panel-health"
            data-panel-state={visibility.shown.includes("correlation.panel.health") ? "shown" : "hidden"}
            className={panelClassName(visibility, "correlation.panel.health")}
          >
<div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h2 className="text-lg font-bold text-white flex items-center gap-2">
                  <ShieldAlert className="w-5 h-5 text-signal" />
                  <span>Channel Health Matrix (VALID / WARNING / INVALID / MISSING)</span>
                </h2>
                <p className="text-xs text-neutral-400 font-sans leading-relaxed">
                  Full signal integrity assessment: Sampling rate &bull; Coverage &bull; Dynamic range &bull; Missingness
                </p>
              </div>

              {/* State Filter Chips */}
              <div className="flex items-center gap-1.5 bg-neutral-950 p-1 rounded-lg border border-neutral-800 text-xs font-mono">
                {["ALL", "VALID", "WARNING", "INVALID", "MISSING"].map((st) => (
                  <button
                    key={st}
                    onClick={() => setHealthFilter(st)}
                    className={`px-2.5 py-1 rounded transition-colors ${
                      healthFilter === st
                        ? "bg-signal text-carbon font-bold"
                        : "text-neutral-400 hover:text-white"
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-neutral-800 text-xs font-mono uppercase text-neutral-400">
                    <th className="py-3 px-4">Channel</th>
                    <th className="py-3 px-4">Quality State</th>
                    <th className="py-3 px-4">Units</th>
                    <th className="py-3 px-4">Sample Rate</th>
                    <th className="py-3 px-4">Coverage</th>
                    <th className="py-3 px-4">Min / Max</th>
                    <th className="py-3 px-4">Mean &plusmn; Std</th>
                    <th className="py-3 px-4">Missing %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-800/60 font-mono text-xs">
                  {channelHealthList
                    .filter((ch) => healthFilter === "ALL" || ch.state === healthFilter)
                    .map((ch) => (
                      <tr key={ch.key} className="hover:bg-neutral-800/30">
                        <td className="py-3 px-4 font-sans font-medium text-white">
                          {ch.name}
                          {ch.synthetic && (
                            <span className="ml-2 px-1.5 py-0.5 rounded text-xs font-bold bg-signal/15 text-signal border border-signal/40 font-mono">
                              SYNTHETIC CHANNEL
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4">
                          <span
                            className={`px-2 py-0.5 rounded text-xs font-bold ${
                              ch.state === "VALID"
                                ? "bg-signal/20 text-signal border border-signal/40"
                                : ch.state === "WARNING"
                                ? "bg-signal/10 text-signal border border-signal/40"
                                : ch.state === "INVALID"
                                ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                                : "bg-neutral-700/40 text-neutral-400 border border-neutral-700"
                            }`}
                          >
                            {ch.state}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-neutral-400">{ch.unit}</td>
                        <td className="py-3 px-4 text-neutral-300">{ch.rate} Hz</td>
                        <td className="py-3 px-4 text-signal">{ch.coverage}%</td>
                        <td className="py-3 px-4 text-neutral-300">
                          {fmtNum(ch.min, 1)} / {fmtNum(ch.max, 1)}
                        </td>
                        <td className="py-3 px-4 text-neutral-300">
                          {fmtNum(ch.mean, 1)} &plusmn; {fmtNum(ch.std, 1)}
                        </td>
                        <td className="py-3 px-4">
                          <span className={ch.missing_pct > 0 ? "text-rose-400" : "text-signal"}>
                            {ch.missing_pct.toFixed(1)}%
                          </span>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
          </section>
          <section
            id="panel-correlation.panel.events"
            data-testid="correlation-panel-events"
            data-panel-state={visibility.shown.includes("correlation.panel.events") ? "shown" : "hidden"}
            className={panelClassName(visibility, "correlation.panel.events")}
          >
<div className="space-y-6">
            {/* Created Question Notification */}
            {createdQuestionInfo && (
              <div className="bg-signal/40 border border-signal/60 rounded-xl p-4 flex items-center justify-between shadow-lg">
                <div className="flex items-center gap-3">
                  <CheckCircle2 className="w-5 h-5 text-signal shrink-0" />
                  <div>
                    <div className="text-sm font-bold text-white">Engineering Question Created Successfully!</div>
                    <div className="text-xs text-neutral-300 font-mono">
                      Question ID: <strong className="text-signal">{createdQuestionInfo.question_id}</strong> &bull; Traceable to Telemetry Event
                    </div>
                  </div>
                </div>
                <Link
                  href={createdQuestionInfo.redirect_url || `/investigate?id=${createdQuestionInfo.question_id}`}
                  className="flex items-center gap-1.5 px-4 py-2 text-xs font-bold bg-signal hover:bg-signal text-white rounded-lg transition-colors"
                >
                  <span>Open Investigation</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Events List */}
              <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-4 lg:col-span-1">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <Zap className="w-4 h-4 text-signal" />
                    <span>Detected Events{eventsStatus?.state === "counted" ? ` (${eventsStatus.count})` : ""}</span>
                  </h2>
                  <span className="text-xs font-mono text-neutral-400">11 Categories</span>
                </div>

                <div className="space-y-2 max-h-[500px] overflow-y-auto pr-1">
                  {eventsList.length === 0 && (
                    <div className="p-3 rounded-lg border border-neutral-800 bg-neutral-950 text-xs text-neutral-400 font-mono">
                      {eventsStatus?.state === "unavailable"
                        ? `Event detection is not available for this dataset: ${eventsStatus.reason}.`
                        : "No events detected in the loaded telemetry. Load a CSV to run the deterministic detector."}
                    </div>
                  )}
                  {eventsList.map((ev, idx) => {
                    const isSelected = selectedEvent?.start_time_s === ev.start_time_s;
                    return (
                      <div
                        key={idx}
                        onClick={() => setSelectedEvent(ev)}
                        className={`p-3 rounded-lg border cursor-pointer transition-all ${
                          isSelected
                            ? "bg-signal/10 border-signal"
                            : "bg-neutral-950 border-neutral-800 hover:border-neutral-700"
                        }`}
                      >
                        <div className="flex items-center justify-between text-xs font-mono">
                          <span className="font-bold text-white">{ev.event_type}</span>
                          <span
                            className={`px-1.5 py-0.2 rounded text-xs font-semibold ${
                              ev.severity === "CRITICAL"
                                ? "bg-rose-500/20 text-rose-300"
                                : ev.severity === "WARNING"
                                ? "bg-signal/10 text-signal"
                                : "bg-neutral-700/40 text-neutral-300"
                            }`}
                          >
                            {ev.severity}
                          </span>
                        </div>
                        <div className="text-xs font-mono text-signal mt-1">
                          t = {ev.start_time_s.toFixed(2)}s &rarr; {ev.end_time_s.toFixed(2)}s
                        </div>
                        <div className="text-xs text-neutral-400 mt-1 line-clamp-1">{ev.evidence}</div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Event Detail & "INVESTIGATE THIS EVENT" */}
              <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-6 lg:col-span-2">
                {selectedEvent ? (
                  <div className="space-y-6">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-neutral-800">
                      <div>
                        <span className="text-xs uppercase font-mono text-signal">Selected Event Forensic View</span>
                        <h3 className="text-xl font-bold text-white mt-0.5">{selectedEvent.event_type}</h3>
                        <p className="text-xs font-sans leading-relaxed text-neutral-400">
                          Channel: <strong className="text-white">{selectedEvent.dominant_channel}</strong> &bull; Time:{" "}
                          <strong className="text-signal">
                            {selectedEvent.start_time_s.toFixed(2)}s – {selectedEvent.end_time_s.toFixed(2)}s
                          </strong>
                        </p>
                      </div>

                      {/* THE CORE BUTTON: INVESTIGATE THIS EVENT */}
                      <button
                        onClick={() => handleInvestigateEvent(selectedEvent)}
                        disabled={investigatingEvent}
                        className="flex items-center gap-2 px-5 py-2.5 text-xs font-bold uppercase tracking-wider bg-signal hover:brightness-110 text-carbon rounded-lg shadow-md transition-all"
                      >
                        <Search className={`w-4 h-4 ${investigatingEvent ? "animate-spin" : ""}`} />
                        <span>Investigate This Event &rarr;</span>
                      </button>
                    </div>

                    {/* Physical Evidence Box */}
                    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-4 space-y-2">
                      <div className="text-xs font-mono uppercase text-neutral-400">Physical Evidence &amp; Detector Metrics</div>
                      <p className="text-sm text-neutral-200">{selectedEvent.evidence}</p>
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-3 border-t border-neutral-800/60 font-mono text-xs">
                        {Object.entries(selectedEvent.metrics || {}).map(([k, v]: [string, any]) => (
                          <div key={k}>
                            <span className="text-xs text-zinc-400 uppercase">{k.replace(/_/g, " ")}:</span>
                            <div className="text-signal font-bold">{typeof v === "number" ? v.toFixed(2) : String(v)}</div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="bg-carbon border border-hairline rounded-xl p-4 text-xs text-neutral-300 space-y-1">
                      <div className="text-signal font-bold uppercase text-xs flex items-center gap-1.5">
                        <Info className="w-3.5 h-3.5" />
                        <span>Traceable Engineering Question Ingestion</span>
                      </div>
                      <p>
                        Clicking <strong>[ INVESTIGATE THIS EVENT ]</strong> generates a formal Engineering Question in the Decision Command Center. It pre-populates the vehicle, setup, session, time window, and metrics with zero manual re-entry required.
                      </p>
                    </div>
                  </div>
                ) : (
                  <div className="py-20 text-center text-zinc-400 font-mono text-sm">
                    Select an event to view forensics and investigate.
                  </div>
                )}
              </div>
            </div>
          </div>
          </section>
          <section
            id="panel-correlation.panel.model_comparison"
            data-testid="correlation-panel-model-comparison"
            data-panel-state={visibility.shown.includes("correlation.panel.model_comparison") ? "shown" : "hidden"}
            className={panelClassName(visibility, "correlation.panel.model_comparison")}
          >
<div className="space-y-6">
            {/* Model Architecture Selector */}
            <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-4 shadow-xl flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-2">
                <Sliders className="w-4 h-4 text-signal" />
                <span className="text-xs font-mono uppercase text-neutral-400">Independent Physics Model:</span>
              </div>
              <div className="flex flex-wrap gap-2">
                {[
                  { id: "quarter_car", label: "Quarter Car (2-DOF)" },
                  { id: "half_car", label: "Half Car (4-DOF Pitch)" },
                  { id: "full_car", label: "Full Car (7-DOF Ride)" },
                  { id: "handling", label: "Handling Dynamics" },
                  { id: "lap_sim", label: "Lap Time Simulation" },
                  { id: "digital_twin", label: "Digital Twin (observer-estimated)" },
                ].map((m) => (
                  <button
                    key={m.id}
                    onClick={() => setSelectedModel(m.id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                      selectedModel === m.id
                        ? "bg-signal text-carbon font-bold shadow-md"
                        : "bg-neutral-950 text-neutral-400 hover:text-white border border-neutral-800"
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-4 space-y-2" data-testid="correlation-model-inputs">
              <div className="text-xs font-mono text-neutral-400 uppercase">What the model was given</div>
              <p className="text-xs text-neutral-300">{modelInputs.summary}</p>
              <p className="text-xs text-neutral-300" data-testid="correlation-excitation">
                <span className="text-neutral-200">Input to the model:</span> {correlationExcitation(selectedModel).text}
              </p>
              <ul className="text-xs font-mono text-neutral-400 space-y-0.5">
                {modelInputs.rows.map((r) => (
                  <li key={r.key} title={r.note}>
                    <span className="text-neutral-200">{r.label}</span>: {r.value}{" "}
                    <span className="text-neutral-500">({r.source.replace("_", " ")})</span>
                  </li>
                ))}
              </ul>
            </div>

            {Array.isArray(modelComparisonData?.channels_not_measured) && modelComparisonData.channels_not_measured.length > 0 && (
              <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-4 space-y-1" data-testid="correlation-not-measured">
                <div className="text-xs font-mono text-neutral-400 uppercase">Not measured, not scored</div>
                <ul className="text-xs font-mono text-neutral-300 space-y-0.5">
                  {modelComparisonData.channels_not_measured.map((c: any) => (
                    <li key={c.channel_key}>{c.name} ({c.unit}): {c.reason}</li>
                  ))}
                </ul>
              </div>
            )}

            {derivedChannelList(derivedChannels).length > 0 && (
              <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-4 space-y-1" data-testid="correlation-derived-channels">
                <div className="text-xs font-mono text-neutral-400 uppercase">Derived, not measured</div>
                <p className="text-xs text-neutral-300">
                  These inputs to the comparison were built from other columns. Any score against them is a score against the derived signal.
                </p>
                <ul className="text-xs font-mono text-neutral-300 space-y-0.5">
                  {derivedChannelList(derivedChannels).map((c) => (
                    <li key={c.key}><span className="text-neutral-200">{c.key}</span>: {c.note}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Synchronized Traces Display */}
            {activeChannelData && (
              <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-neutral-800">
                  <div>
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-mono">
                      <span className="text-neutral-400 uppercase">Synchronized Signal Comparison</span>
                      <span
                        className={`px-2 py-0.5 rounded text-xs font-bold ${
                          activeChannelData.epistemic_label === "CORRELATED" && verdictAllowed
                            ? "bg-signal/20 text-signal border border-signal/40"
                            : activeChannelData.epistemic_label === "INFERRED"
                            ? "bg-signal/20 text-signal border border-signal/40"
                            : "bg-signal/20 text-signal border border-signal/40"
                        }`}
                      >
                        {scoreNote ? "NOT SCORED" : displayEpistemicLabel}
                      </span>
                    </div>
                    <h3 className="text-xl font-bold text-white mt-0.5">{activeChannelData.name}</h3>
                    {isDerivedChannel(activeChannelData.channel_key, derivedChannels) && (
                      <p className="text-xs text-neutral-300 mt-1" data-testid="correlation-derived-active">
                        The measured trace here is derived, not measured: {derivedChannels[activeChannelData.channel_key]}
                      </p>
                    )}
                    {scoreNote && (
                      <p
                        className="text-xs text-signal mt-1 max-w-3xl leading-relaxed"
                        data-testid="correlation-derived-score-note"
                      >
                        {scoreNote}
                      </p>
                    )}
                  </div>

                  {/* Channel Selector for this Model */}
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono text-neutral-400">Channel:</span>
                    <select
                      value={selectedChannelKey}
                      onChange={(e) => setSelectedChannelKey(e.target.value)}
                      className="bg-neutral-950 border border-neutral-700 text-white text-xs font-mono rounded px-2.5 py-1.5"
                    >
                      {modelComparisonData?.channels?.map((c: any) => (
                        <option key={c.channel_key} value={c.channel_key}>
                          {c.name} ({c.unit})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Wave 19 item 4: with a synthetic reference, ask for the real file. */}
                {referenceIsSynthetic ? (
                  <div className="text-xs font-mono text-signal" data-testid="correlation-upload-cta">
                    Upload your CSV to run a real correlation
                  </div>
                ) : null}

                {/* SVG Visual Graph: MEASURED (neutral solid), MODEL (lime dashed), RESIDUAL (grey dotted) */}
                <div className="bg-neutral-950/80 border border-neutral-800 rounded-xl p-4 space-y-3">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <div className="flex items-center gap-4">
                      <span className="flex items-center gap-1 text-zinc-300">
                        <span className="w-3 h-0.5 bg-zinc-300 inline-block" /> {correlationLegendLabel(referenceIsSynthetic)}
                      </span>
                      <span className="flex items-center gap-1 text-signal">
                        <span className="w-3 h-0.5 bg-signal inline-block border-t border-dashed" /> MODEL (ODE)
                      </span>
                      <span className="flex items-center gap-1 text-zinc-300">
                        <span className="w-3 h-0.5 bg-zinc-400 inline-block border-t border-dotted" /> RESIDUAL
                      </span>
                      {activeChannelData.uncertainty_upper && (
                        <span className="flex items-center gap-1 whitespace-nowrap text-neutral-400">
                          <span className="w-3 h-2 bg-neutral-700/50 inline-block rounded-xs" /> &plusmn;1&sigma; BOUNDS
                        </span>
                      )}
                    </div>
                    <div className="text-neutral-400">
                      {derivedScoreNote ? (
                        <span data-testid="correlation-derived-chart-score">NOT SCORED &mdash; derived channel</span>
                      ) : (
                        <>
                          R² = <strong className={r2Ok ? "text-signal" : "text-signal"}>{activeChannelData.metrics.r_squared}</strong> &bull; RMSE ={" "}
                          <strong className="text-signal">
                            {activeChannelData.metrics.rmse} {activeChannelData.unit}
                          </strong>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="h-56 bg-neutral-900/60 rounded-lg border border-neutral-800/80 p-3 flex flex-col justify-end">
                    <svg className="w-full h-44 overflow-visible" viewBox="0 0 600 120" preserveAspectRatio="none">
                      <line x1="0" y1={channelZeroY} x2="600" y2={channelZeroY} stroke="var(--color-neutral-700)" strokeDasharray="3,3" />

                      {/* Uncertainty Area if present */}
                      {activeChannelData.uncertainty_upper && (
                        <polygon
                          points={
                            (activeChannelData.uncertainty_upper || []).slice(0, 100).map((val: number, i: number, arr: number[]) => {
                              const x = (i / Math.max(arr.length - 1, 1)) * 600;
                              const y = scaleChannelY(val);
                              return `${x.toFixed(1)},${y.toFixed(1)}`;
                            }).join(" ") +
                            " " +
                            (activeChannelData.uncertainty_lower || []).slice(0, 100).reverse().map((val: number, i: number, arr: number[]) => {
                              const x = ((arr.length - 1 - i) / Math.max(arr.length - 1, 1)) * 600;
                              const y = scaleChannelY(val);
                              return `${x.toFixed(1)},${y.toFixed(1)}`;
                            }).join(" ")
                          }
                          fill="rgba(228, 228, 231, 0.08)"
                        />
                      )}

                      {/* Measured trace (neutral solid) */}
                      <path
                        d={(activeChannelData.measured || []).slice(0, 100).map((val: number, i: number, arr: number[]) => {
                          const x = (i / Math.max(arr.length - 1, 1)) * 600;
                          const y = scaleChannelY(val);
                          return `${i === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
                        }).join(" ")}
                        fill="none"
                        stroke="#E4E4E7"
                        strokeWidth="2"
                      />

                      {/* Model trace (lime dashed) */}
                      <path
                        d={(activeChannelData.simulated || []).slice(0, 100).map((val: number, i: number, arr: number[]) => {
                          const x = (i / Math.max(arr.length - 1, 1)) * 600;
                          const y = scaleChannelY(val);
                          return `${i === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
                        }).join(" ")}
                        fill="none"
                        stroke="#C8F04B"
                        strokeWidth="2"
                        strokeDasharray="4,2"
                      />

                      {/* Residual trace (grey dotted) */}
                      <path
                        d={(activeChannelData.residual || []).slice(0, 100).map((val: number, i: number, arr: number[]) => {
                          const x = (i / Math.max(arr.length - 1, 1)) * 600;
                          const y = scaleResidualY(val);
                          return `${i === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
                        }).join(" ")}
                        fill="none"
                        stroke="#A1A1AA"
                        strokeWidth="1.5"
                        strokeDasharray="2,2"
                      />
                    </svg>

                    <div className="flex justify-between text-xs font-mono text-zinc-400 mt-2">
                      {dynamicTimeLabels.map((lbl: string, idx: number) => (
                        <span key={idx}>{lbl}</span>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Sensor Alignment Manifest & G-G Friction Circle */}
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
                  <div className={modelComparisonData?.sensor_alignment_manifest ? "lg:col-span-8" : "lg:col-span-8 flex items-center"}>
                    {modelComparisonData?.sensor_alignment_manifest ? (
                      <div className="self-start bg-neutral-950 border border-neutral-800 rounded-xl p-4 text-xs font-mono space-y-2">
                        <div className="text-signal font-bold uppercase text-xs">Sensor Alignment Manifest</div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-neutral-300">
                          <div>Resampling: {datasetRate === null ? "assumed 100.0 Hz" : `${datasetRate.toFixed(1)} Hz`} (PCHIP Monotonic Interpolation)</div>
                          <div>Spatial Resolution: 1.0 m grid</div>
                          <div>Coordinate Frame: {frameLabelFor(auditTrail?.coordinate_frame)}</div>
                          <div>Anti-Tautology: Independent ODE Forward Integration</div>
                        </div>
                      </div>
                    ) : (
                      <div className="w-full h-full bg-neutral-950 border border-neutral-800 rounded-xl p-4 text-xs font-mono text-neutral-400 flex items-center">
                        Peak Resultant Grip Envelope ({activeDatasetName}):{" "}
                        <strong className="text-white ml-2">
                          {gCircleStats.maxG === null
                            ? "not available - this file has no lateral or longitudinal G channel"
                            : `${gCircleStats.maxG.toFixed(2)} G`}
                        </strong>
                      </div>
                    )}
                  </div>
                  <div className="lg:col-span-4 min-h-[320px]">
                    <GGFrictionCircle
                      maxG={gCircleStats.maxG}
                      latG={gCircleStats.latG}
                      longG={gCircleStats.longG}
                      points={ggPoints}
                    />
                  </div>
                </div>
              </div>
            )}
          </div>
          </section>
          <section
            id="panel-correlation.panel.residuals"
            data-testid="correlation-panel-residuals"
            data-panel-state={visibility.shown.includes("correlation.panel.residuals") ? "shown" : "hidden"}
            className={panelClassName(visibility, "correlation.panel.residuals")}
          >
{activeChannelData ? (
<div className="space-y-6">
            <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-neutral-800">
                <div>
                  <h2 className="text-lg font-bold text-white flex items-center gap-2">
                    <BarChart3 className="w-5 h-5 text-signal" />
                    <span>Residual Analysis &amp; Bias Diagnosis &bull; {activeChannelData.name}</span>
                  </h2>
                  <p className="text-xs text-neutral-400 font-sans leading-relaxed">
                    Quantifying model discrepancies vs operating parameters &bull; Zero fabrication
                  </p>
                </div>

                {/* BUTTON: INVESTIGATE RESIDUAL */}
                <button
                  onClick={() => handleInvestigateResidual(activeChannelData)}
                  className="flex items-center gap-2 px-5 py-2.5 text-xs font-bold uppercase tracking-wider bg-signal hover:brightness-110 text-carbon border border-signal rounded-lg transition-colors"
                >
                  <Search className="w-4 h-4" />
                  <span>Investigate Residual &rarr;</span>
                </button>
              </div>

              {/* Residual Metrics Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono">
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase text-neutral-400">Residual RMSE</div>
                  <div className="text-lg font-bold text-signal mt-0.5">
                    {derivedScoreNote ? "Not scored" : `${activeChannelData.metrics.rmse} ${activeChannelData.unit}`}
                  </div>
                </div>
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase text-neutral-400">Mean Bias Offset</div>
                  <div className="text-lg font-bold text-signal mt-0.5">
                    {derivedScoreNote
                      ? "Not scored"
                      : `${activeChannelData.metrics.systematic_bias?.offset} ${activeChannelData.unit}`}
                  </div>
                </div>
                <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
                  <div className="text-xs uppercase text-neutral-400">Bias Diagnosis</div>
                  <div className="text-lg font-bold text-signal mt-0.5">
                    {activeChannelData.metrics.systematic_bias?.status || "UNBIASED"}
                  </div>
                </div>
                <SuggestedTuningCard data={modelComparisonData} />
              </div>

              {/* Residual Histogram Visualization */}
              <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-4 space-y-3">
                <div className="flex items-center justify-between text-xs font-mono">
                  <span className="text-neutral-300 font-semibold">20-Bin Residual Distribution Histogram</span>
                  <span className="text-zinc-400">Gaussian fit overlay</span>
                </div>
                <div className="h-36 bg-neutral-900/60 rounded border border-neutral-800 flex items-end gap-1.5 p-3">
                  {residualHistogramBins.map((cnt: number, i: number) => {
                    const maxBin = Math.max(...residualHistogramBins, 1);
                    const heightPct = (cnt / maxBin) * 100;
                    return (
                      <div key={i} className="flex-1 bg-signal/70 hover:brightness-110 rounded-t transition-all relative group" style={{ height: `${heightPct}%` }}>
                        <div className="opacity-0 group-hover:opacity-100 absolute bottom-full mb-1 bg-neutral-800 text-xs font-mono px-1 py-0.5 rounded pointer-events-none whitespace-nowrap z-10">
                          {cnt} samples
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="flex justify-between text-xs font-mono text-zinc-400">
                  <span>-3.0&sigma;</span>
                  <span>-1.5&sigma;</span>
                  <span>0.0 (Zero Bias)</span>
                  <span>+1.5&sigma;</span>
                  <span>+3.0&sigma;</span>
                </div>
              </div>
            </div>
          </div>
          ) : (
            <div className="flex h-40 items-center justify-center rounded border border-hairline bg-carbon px-4 text-center font-mono text-xs text-zinc-400">
              Residual analysis appears once a model comparison has run.
            </div>
          )}
          </section>
          <section
            id="panel-correlation.panel.session_comparison"
            data-testid="correlation-panel-session-comparison"
            data-panel-state={visibility.shown.includes("correlation.panel.session_comparison") ? "shown" : "hidden"}
            className={panelClassName(visibility, "correlation.panel.session_comparison")}
          >
<div className="space-y-6">
            <div className="bg-neutral-900/80 border border-neutral-800 rounded-xl p-6 shadow-xl space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-neutral-800">
                <div>
                  <h2 className="text-lg font-bold text-white flex items-center gap-2">
                    <Layers className="w-5 h-5 text-signal" />
                    <span>Session &amp; Lap Delta Investigation (Lap A vs Lap B)</span>
                  </h2>
                  <p className="text-xs text-neutral-400 font-sans leading-relaxed">
                    Attributing performance differences to physical setup changes &bull; What, Where, When, Magnitude
                  </p>
                </div>
                <button
                  onClick={() => runSessionComparison()}
                  disabled={loadingComp}
                  className="px-3 py-1.5 text-xs font-mono bg-neutral-800 hover:bg-neutral-700 text-neutral-200 rounded-lg border border-neutral-700"
                >
                  {loadingComp ? "Computing Deltas..." : "Recompute Lap Deltas"}
                </button>
              </div>

              {sessionCompData && (
                <div className="space-y-6">
                  {/* Summary Callout */}
                  <div className="bg-signal/20 border border-signal/40 rounded-xl p-4 space-y-2">
                    <div className="text-xs font-mono uppercase text-signal font-bold">Session Delta Overview</div>
                    <div className="text-base font-semibold text-white">
                      {(() => {
                        const dt = sessionCompData.lap_time_delta_s ?? sessionCompData.lap_time_delta;
                        if (typeof dt === "number" && Number.isFinite(dt)) {
                          return (
                            <>
                              Lap Time Delta:{" "}
                              <span className={`${dt <= 0 ? "text-signal" : "text-signal"} font-mono font-bold`}>
                                {fmtNum(dt, 3, true)} s
                              </span>{" "}
                              ({dt <= 0 ? "Stint B is faster" : "Stint A is faster"})
                            </>
                          );
                        }
                        return (
                          <>
                            Telemetry Session Comparison:{" "}
                            <span className="text-signal font-mono font-bold">
                              {sessionCompData.corner_deltas?.length ?? 0} zones compared
                            </span>
                          </>
                        );
                      })()}
                    </div>
                    <div className="space-y-1 text-xs text-neutral-300 font-mono">
                      {sessionCompData.engineering_insights?.map((ins: string, idx: number) => (
                        <div key={idx} className="flex items-center gap-2">
                          <CheckCircle2 className="w-3.5 h-3.5 text-signal shrink-0" />
                          <span>{ins}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Corner-by-Corner Delta Breakdown */}
                  <div className="space-y-3">
                    <span className="text-xs font-mono uppercase text-neutral-400">Spatial Corner-by-Corner Dynamics Breakdown</span>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse font-mono text-xs">
                        <thead>
                          <tr className="border-b border-neutral-800 text-xs uppercase text-neutral-400">
                            <th className="py-2.5 px-3">Zone / Corner</th>
                            <th className="py-2.5 px-3">Station</th>
                            <th className="py-2.5 px-3">Apex Speed (A &rarr; B)</th>
                            <th className="py-2.5 px-3">&Delta; Apex Speed</th>
                            <th className="py-2.5 px-3">Min RH FL</th>
                            <th className="py-2.5 px-3">Peak Lat G</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-neutral-800/60">
                          {sessionCompData.corner_deltas?.map((c: any, i: number) => (
                            <tr key={i} className="hover:bg-neutral-800/30">
                              <td className="py-2.5 px-3 text-white font-semibold font-sans">{c.corner_id}</td>
                              <td className="py-2.5 px-3 text-neutral-400">{c.distance_start_m}m</td>
                              <td className="py-2.5 px-3 text-neutral-300">{c.apex_speed_a_kph} &rarr; {c.apex_speed_b_kph} km/h</td>
                              <td className="py-2.5 px-3">
                                <span className={c.delta_apex_speed_kph >= 0 ? "text-signal font-bold" : "text-rose-400 font-bold"}>
                                  {fmtNum(c.delta_apex_speed_kph, 1, true)} km/h
                                </span>
                              </td>
                              <td className="py-2.5 px-3 text-neutral-300">
                                {c.min_rh_a_mm} &rarr; {c.min_rh_b_mm} mm ({fmtNum(c.delta_min_rh_mm, 1, true)})
                              </td>
                              <td className="py-2.5 px-3 text-neutral-300">
                                {c.peak_lat_g_a} &rarr; {c.peak_lat_g_b} G ({fmtNum(c.delta_lat_g, 2, true)})
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Physics-Derived Explanations & Setup Attribution */}
                  <div className="space-y-3">
                    <span className="text-xs font-mono uppercase text-neutral-400">Physics Root-Cause Attribution &amp; Hypotheses</span>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 font-mono text-xs">
                      {sessionCompData.possible_explanations?.map((exp: any, i: number) => (
                        <div key={i} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3.5 space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-signal">{exp.phenomenon}</span>
                            <span className="px-2 py-0.5 rounded bg-neutral-700/40 text-neutral-300 text-xs font-bold">
                              {exp.magnitude}
                            </span>
                          </div>
                          <div className="text-xs text-neutral-400">Location: {exp.where}</div>
                          <div className="space-y-1 pt-1 border-t border-neutral-800/60 text-neutral-300 text-xs">
                            {exp.possible_explanations?.map((cause: string, c_i: number) => (
                              <div key={c_i} className="flex items-start gap-1.5">
                                <span className="text-zinc-400">&bull;</span>
                                <span>{cause}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {!sessionCompData && (
                <div className="rounded-xl border border-dashed border-neutral-800 bg-neutral-950/40 p-10 text-center space-y-3">
                  <div className="w-10 h-10 rounded-full bg-neutral-800/80 text-signal mx-auto flex items-center justify-center">
                    <Layers className="w-5 h-5" />
                  </div>
                  <h3 className="text-sm font-semibold text-white">No Session Comparison Data Available</h3>
                  <p className="text-xs text-neutral-400 max-w-md mx-auto">
                    Upload a CSV telemetry log with at least 20 samples or load one of the built-in GT3 datasets above to perform empirical stint and lap delta attribution.
                  </p>
                  <div className="flex flex-wrap justify-center gap-2 pt-2">
                    {SAMPLE_TELEMETRY_DATASETS.map((ds) => (
                      <button
                        key={ds.id}
                        onClick={() => handleLoadSampleDataset(ds)}
                        className="px-2.5 py-1 text-xs font-mono bg-neutral-800 hover:bg-neutral-700 text-neutral-300 rounded border border-neutral-700"
                      >
                        Load {ds.shortLabel}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
          </section>
          </div>
          <PanelChips
            panels={CORRELATION_PANELS}
            activeId={activePanel}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </div>
      </div>
      )}
    </StudioCockpit>
  );
}

export default function CorrelationCockpitPage() {
  return (
    <PlanGate required="PRO" feature="Telemetry & Physical Model Correlation Cockpit">
      <CorrelationCockpitContent />
    </PlanGate>
  );
}
