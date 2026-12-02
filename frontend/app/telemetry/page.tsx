"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  Gauge,
  RefreshCw,
  ShieldAlert,
  Upload,
} from "lucide-react";
import { apiFetch } from "../../lib/api";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { item } from "../../components/records/items";
import { isSampleTelemetryFilename } from "../../lib/sampleTelemetry";

/**
 * Wave 15 item 3: the telemetry home.
 *
 * Upload a session (same /telemetry/analyse contract the correlation cockpit
 * uses), then reopen it later and read every channel, QA row, health verdict and
 * lap segment the analysis produced. Nothing here is inferred: the tables are
 * the stored /analyse payload rendered as-is.
 */

interface SessionRow {
  session_id: string;
  name: string;
  filename: string;
  uploaded_at: string;
  pipeline_status: string;
  n_samples: number | null;
  duration_s: number | null;
  sample_rate_hz: number | null;
  n_channels: number;
  n_segments: number;
  health_status: string | null;
  blocking_reasons: string[];
}

const PANELS = [
  item("telemetry.panel.sessions", "Your sessions", "panel", 2),
  item("telemetry.panel.qa", "QA", "panel", 2),
  item("telemetry.panel.channels", "Channel map", "panel", 2),
  item("telemetry.panel.health", "Health per channel", "panel", 2),
  item("telemetry.panel.segments", "Lap segments", "panel", 2),
];
const INVENTORY = [
  item("telemetry.number.samples", "Samples", "number", 1),
  item("telemetry.number.duration", "Duration", "number", 1),
  item("telemetry.number.rate", "Sample rate", "number", 1),
  item("telemetry.number.channels", "Channels", "number", 1),
  item("telemetry.number.speed", "Mean speed and peak g", "number", 2),
  item("telemetry.control.upload", "Upload a telemetry session", "action", 1),
  item("telemetry.control.label", "Session label", "control", 1),
  item("telemetry.action.refresh", "Refresh sessions", "action", 1),
  item("telemetry.action.correlation", "Correlation cockpit", "action", 1),
  ...PANELS,
];

function fmt(value: unknown, digits = 2, fallback = "-"): string {
  if (value === null || value === undefined || value === "") return fallback;
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  return num.toFixed(digits);
}

function StatusPill({ status }: { status?: string | null }) {
  const ok = status === "ACCEPTED";
  const warn = status === "ACCEPTED_WITH_WARNINGS";
  const cls = ok
    ? "bg-[#C8F04B]/10 text-[#C8F04B] border-[#C8F04B]/40"
    : warn
    ? "bg-panel text-gray-100 border-signal"
    : "bg-red-500/10 text-red-300 border-red-500/40";
  return (
    <span className={`px-2 py-0.5 rounded border text-xs font-bold font-mono ${cls}`}>
      {status || "UNKNOWN"}
    </span>
  );
}

export default function TelemetrySessionsPage() {
  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [listError, setListError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [sessionName, setSessionName] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadNote, setUploadNote] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadSessions = useCallback(async () => {
    setLoadingList(true);
    try {
      const res = await apiFetch("/api/v1/telemetry/sessions");
      if (res.status === 401) {
        setSessions([]);
        setListError(null);
        return;
      }
      if (!res.ok) {
        throw new Error(`Could not load sessions (HTTP ${res.status})`);
      }
      const body = await res.json();
      setSessions(Array.isArray(body?.sessions) ? body.sessions : []);
      setListError(null);
    } catch (err: any) {
      setListError(err?.message || "Could not load sessions.");
    } finally {
      setLoadingList(false);
    }
  }, []);

  const openSession = useCallback(async (sessionId: string) => {
    setSelectedId(sessionId);
    setLoadingDetail(true);
    setDetailError(null);
    try {
      const res = await apiFetch(`/api/v1/telemetry/sessions/${encodeURIComponent(sessionId)}`);
      if (res.status === 401) {
        setDetail(null);
        setDetailError("Sign in to view stored session details.");
        return;
      }
      if (!res.ok) {
        throw new Error(`Could not open session (HTTP ${res.status})`);
      }
      setDetail(await res.json());
    } catch (err: any) {
      setDetail(null);
      setDetailError(err?.message || "Could not open session.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setUploadError(`Rejected "${file.name}": only CSV telemetry logs are accepted.`);
      return;
    }
    setUploadError(null);
    setUploadNote(null);
    setIsUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      if (sessionName.trim()) {
        form.append("session_name", sessionName.trim());
      }
      const res = await apiFetch("/api/v1/telemetry/analyse", { method: "POST", body: form });
      if (res.status === 401) {
        setUploadError("Sign in to upload and store telemetry sessions.");
        return;
      }
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        const reasons: string[] = body?.detail?.blocking_reasons ?? [];
        setUploadError(
          reasons.length > 0
            ? `Rejected "${file.name}": ${reasons.join("; ")}`
            : body?.detail?.error || body?.detail || `Analysis failed (HTTP ${res.status}).`
        );
        return;
      }
      setUploadNote(
        isSampleTelemetryFilename(file.name)
          ? `Analysed "${file.name}" - this is a bundled sample file, not your car.`
          : `Analysed and stored "${file.name}".`
      );
      await loadSessions();
      if (body?.session_id) {
        await openSession(body.session_id);
      }
    } catch (err: any) {
      setUploadError(err?.message || "Upload failed.");
    } finally {
      setIsUploading(false);
    }
  };

  const channelRows = useMemo(() => {
    const map = detail?.channel_map ?? {};
    return Object.entries(map).map(([key, info]: [string, any]) => ({
      key,
      standard_key: info?.standard_key ?? key,
      raw_name: info?.raw_name ?? "-",
      unit: info?.inferred_unit ?? "-",
      confidence: info?.confidence,
      column_index: info?.column_index,
      warnings: info?.warnings ?? [],
    }));
  }, [detail]);

  const healthRows = useMemo(() => {
    const channels = detail?.health?.channels ?? {};
    return Object.entries(channels).map(([key, h]: [string, any]) => ({
      key,
      channel_name: h?.channel_name ?? key,
      units: h?.units ?? "-",
      quality_state: h?.quality_state ?? "UNKNOWN",
      sample_count: h?.sample_count,
      sample_rate_hz: h?.sample_rate_hz,
      missing_pct: h?.missing_pct,
      min_val: h?.min_val,
      max_val: h?.max_val,
      mean_val: h?.mean_val,
      std_val: h?.std_val,
      flatline: h?.flatline_detected,
      spikes: h?.spike_count,
      warnings: h?.warnings ?? [],
      blockers: h?.blockers ?? [],
    }));
  }, [detail]);

  const qa = detail?.qa;
  const summary = detail?.summary;
  const segments: any[] = Array.isArray(detail?.segments) ? detail.segments : [];

  const layers = useStudioLayers("telemetry");
  const deck = usePanelDeck(layers, PANELS);
  const has = (v: unknown) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  const numbers: CockpitNumber[] = detail ? ([
    has(summary?.n_samples) ? { id: "telemetry.number.samples", label: "Samples", value: String(summary.n_samples), tone: "plain" as const } : null,
    has(summary?.duration_s) ? { id: "telemetry.number.duration", label: "Duration", value: fmt(summary.duration_s, 1), unit: "s" } : null,
    has(summary?.sample_rate_hz) ? { id: "telemetry.number.rate", label: "Sample rate", value: fmt(summary.sample_rate_hz, 1), unit: "Hz" } : null,
    { id: "telemetry.number.channels", label: "Channels", value: String(channelRows.length) },
  ] as (CockpitNumber | null)[]).filter((n): n is CockpitNumber => n !== null) : [];
  const col: { label: string; value: string; unit?: string }[] = detail ? [
    has(summary?.mean_speed_ms) ? { label: "Mean speed", value: fmt(summary.mean_speed_ms, 2), unit: "m/s" } : null,
    has(summary?.peak_lat_g) ? { label: "Peak lat", value: fmt(summary.peak_lat_g, 2), unit: "g" } : null,
    has(summary?.peak_long_g) ? { label: "Peak long", value: fmt(summary.peak_long_g, 2), unit: "g" } : null,
    has(summary?.peak_vert_g) ? { label: "Peak vert", value: fmt(summary.peak_vert_g, 2), unit: "g" } : null,
    Array.isArray(qa?.dropout_intervals) ? { label: "Dropout intervals", value: String(qa.dropout_intervals.length) } : has(qa?.dropout_intervals) ? { label: "Dropout intervals", value: String(qa.dropout_intervals) } : null,
    has(qa?.rate_mismatch_pct) ? { label: "Rate mismatch", value: fmt(qa.rate_mismatch_pct, 2), unit: "%" } : null,
    has(detail?.health?.rate_jitter_pct) ? { label: "Rate jitter", value: fmt(detail.health.rate_jitter_pct, 2), unit: "%" } : null,
    has(qa?.total_warnings) ? { label: "QA warnings", value: String(qa.total_warnings) } : null,
  ].filter((r): r is { label: string; value: string; unit?: string } => r !== null) : [];
  const vstatus = detail ? (detail.health?.status ?? detail.health_status ?? detail.pipeline_status) : null;

  const th = "px-2 py-1.5 text-left";
  const tbl = "w-full text-xs font-mono";
  const thead = "border-b border-hairline text-gray-400";
  const trow = "border-t border-white/5";
  const noSession = <p className="text-xs text-gray-400">Select a session to see this.</p>;
  const heading = (t: string, icon: React.ReactNode) => (
    <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-gray-300">{icon}{t}</h3>
  );

  const sessionsPanel = (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">Your sessions</h3>
        <span className="font-mono text-xs text-gray-400">{sessions.length} stored</span>
      </div>
      {listError && <p role="alert" className="text-xs text-red-300">{listError}</p>}
      {!listError && sessions.length === 0 && !loadingList && (
        <p className="text-xs text-gray-400">No sessions yet. Upload a CSV to inspect every channel and QA row.</p>
      )}
      <ul className="space-y-2">
        {sessions.map((row) => (
          <li key={row.session_id}>
            <button
              onClick={() => void openSession(row.session_id)}
              className={`w-full rounded border px-3 py-2 text-left transition-colors ${selectedId === row.session_id ? "border-signal bg-signal/10" : "border-hairline bg-carbon hover:border-gray-500"}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-xs font-semibold text-white">{row.name}</span>
                <StatusPill status={row.health_status || row.pipeline_status} />
              </div>
              <div className="mt-1 flex flex-wrap gap-x-3 font-mono text-xs text-gray-400">
                <span>{row.n_channels} channels</span>
                {has(row.duration_s) && <span>{fmt(row.duration_s, 1)} s</span>}
                <span>{row.n_segments} segments</span>
                <span>{row.uploaded_at}</span>
              </div>
            </button>
          </li>
        ))}
      </ul>
      {loadingDetail && <p className="mt-2 text-xs text-gray-400">Loading session...</p>}
      {detailError && <p role="alert" className="mt-2 text-xs text-red-300">{detailError}</p>}
    </div>
  );

  const qaPanel = !detail ? noSession : (
    <div>
      {heading("QA", <Gauge className="h-3.5 w-3.5" />)}
      {Array.isArray(detail.blocking_reasons) && detail.blocking_reasons.length > 0 && (
        <p className="mb-2 flex items-start gap-1.5 text-xs text-red-300"><ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />{detail.blocking_reasons.join("; ")}</p>
      )}
      <dl className="grid grid-cols-1 gap-2 font-mono text-xs sm:grid-cols-2">
        <div className="rounded border border-hairline bg-carbon p-2">Dead sensors: {(qa?.dead_channels ?? []).join(", ") || "none"}</div>
        <div className="rounded border border-hairline bg-carbon p-2">Missing channels: {(qa?.channels_missing ?? []).join(", ") || "none"}</div>
      </dl>
      {detail?.model_note && <p className="mt-2 font-mono text-xs text-gray-400">{detail.model_note}</p>}
    </div>
  );

  const channelsPanel = !detail ? noSession : (
    <div>
      {heading(`Channel map (${channelRows.length})`, <Activity className="h-3.5 w-3.5" />)}
      <div className="overflow-x-auto">
        <table className={tbl}>
          <thead className={thead}><tr>
            <th className={th}>Standard key</th><th className={th}>Raw column (alias)</th><th className={th}>Unit</th><th className={th}>Col</th><th className={th}>Conf.</th><th className={th}>Warnings</th>
          </tr></thead>
          <tbody>
            {channelRows.map((row) => (
              <tr key={row.key} className={trow}>
                <td className="px-2 py-1.5 text-signal">{row.standard_key}</td>
                <td className="px-2 py-1.5 text-gray-100">{row.raw_name}</td>
                <td className="px-2 py-1.5 text-gray-400">{row.unit}</td>
                <td className="px-2 py-1.5 text-gray-400">{row.column_index ?? ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{has(row.confidence) ? fmt(row.confidence, 2) : ""}</td>
                <td className="px-2 py-1.5 text-gray-100">{(row.warnings || []).join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );

  const healthPanel = !detail ? noSession : (
    <div>
      {heading(`Health per channel (${healthRows.length})`, <ShieldAlert className="h-3.5 w-3.5" />)}
      <div className="overflow-x-auto">
        <table className={tbl}>
          <thead className={thead}><tr>
            <th className={th}>Channel</th><th className={th}>State</th><th className={th}>Samples</th><th className={th}>Missing %</th><th className={th}>Min</th><th className={th}>Max</th><th className={th}>Mean</th><th className={th}>Std</th><th className={th}>Flat</th><th className={th}>Spikes</th><th className={th}>Notes</th>
          </tr></thead>
          <tbody>
            {healthRows.map((row) => (
              <tr key={row.key} className={trow}>
                <td className="px-2 py-1.5 text-gray-100">{row.channel_name}<span className="text-gray-500"> ({row.units})</span></td>
                <td className={`px-2 py-1.5 ${row.quality_state === "GOOD" ? "text-signal" : row.quality_state === "DEGRADED" ? "text-gray-100" : "text-red-300"}`}>{row.quality_state}</td>
                <td className="px-2 py-1.5 text-gray-400">{row.sample_count ?? ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{has(row.missing_pct) ? fmt(row.missing_pct, 2) : ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{has(row.min_val) ? fmt(row.min_val, 2) : ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{has(row.max_val) ? fmt(row.max_val, 2) : ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{has(row.mean_val) ? fmt(row.mean_val, 2) : ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{has(row.std_val) ? fmt(row.std_val, 3) : ""}</td>
                <td className="px-2 py-1.5 text-gray-400">{row.flatline ? "yes" : "no"}</td>
                <td className="px-2 py-1.5 text-gray-400">{row.spikes ?? 0}</td>
                <td className="px-2 py-1.5 text-gray-100">{[...(row.warnings || []), ...(row.blockers || [])].join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );

  const segmentsPanel = !detail ? noSession : (
    <div>
      {heading(`Lap segments (${segments.length})`, <Activity className="h-3.5 w-3.5" />)}
      {segments.length === 0 ? (
        <p className="text-xs text-gray-400">No segments were detected in this session.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className={tbl}>
            <thead className={thead}><tr>
              <th className={th}>Label</th><th className={th}>Start (s)</th><th className={th}>End (s)</th><th className={th}>Duration (s)</th><th className={th}>Peak lat (g)</th><th className={th}>Peak long (g)</th><th className={th}>Peak speed</th>
            </tr></thead>
            <tbody>
              {segments.map((seg, idx) => (
                <tr key={`${seg.label}-${idx}`} className={trow}>
                  <td className="px-2 py-1.5 text-gray-100">{seg.label}</td>
                  {[seg.t_start, seg.t_end, seg.duration_s, seg.peak_lat_g, seg.peak_long_g, seg.peak_speed].map((v, i) => (
                    <td key={i} className="px-2 py-1.5 text-gray-400">{has(v) ? fmt(v, 2) : ""}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  return (
    <StudioShell
      pageId="telemetry"
      title="Telemetry sessions"
      subtitle="Every uploaded session keeps its channel map, QA rows, health verdict and lap segments."
      status={detail ? { label: String(vstatus ?? "Unknown").replace(/_/g, " ").toLowerCase(), tone: vstatus === "ACCEPTED" ? "ok" : vstatus === "ACCEPTED_WITH_WARNINGS" ? "warn" : "bad" } : { label: "No session open", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: isUploading ? "Analysing..." : "Choose CSV and analyse", onClick: () => fileInputRef.current?.click(), disabled: isUploading, loading: isUploading }}
      secondaryActions={
        <>
          <button onClick={() => void loadSessions()} className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal">
            <RefreshCw className={`h-3 w-3 ${loadingList ? "animate-spin" : ""}`} /> Refresh
          </button>
          <Link href="/correlation" className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal">
            Correlation cockpit <ArrowRight className="h-3 w-3" />
          </Link>
        </>
      }
      leftCards={
        <>
          <VerdictRail
            status={vstatus ?? "NOT_RUN"}
            statusLabel={detail ? String(vstatus ?? "").replace(/_/g, " ").toLowerCase() : undefined}
            heroes={detail && has(summary?.duration_s) ? [{ label: "Duration", value: fmt(summary.duration_s, 1), unit: "s" }] : []}
          >
            <p className="text-xs text-gray-400">{detail ? (detail.session_name || detail.name) : "Open a stored session to see its health verdict."}</p>
          </VerdictRail>
          <StudioCard title="Upload a telemetry session" testId="telemetry-upload">
            <input
              type="text"
              value={sessionName}
              onChange={(e) => setSessionName(e.target.value)}
              aria-label="Session label"
              placeholder="Session label (optional)"
              className="w-full rounded border border-hairline bg-carbon px-3 py-2 text-xs text-gray-200 placeholder-gray-500 focus:border-signal focus:outline-none"
            />
            <input type="file" accept=".csv" ref={fileInputRef} className="hidden" onChange={handleUpload} data-testid="telemetry-upload-input" />
            {uploadError && (
              <p role="alert" className="mt-2 flex items-start gap-1.5 text-xs text-red-300"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />{uploadError}</p>
            )}
            {uploadNote && (
              <p className="mt-2 flex items-start gap-1.5 text-xs text-signal"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />{uploadNote}</p>
            )}
          </StudioCard>
        </>
      }
      numbersColumn={col.length ? { rows: col, title: "Session numbers" } : undefined}
      footer={detail ? { runAt: detail.uploaded_at ?? null, acceptance: vstatus === "ACCEPTED" ? "session accepted" : null } : undefined}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <PanelDeck
        layers={layers}
        deck={deck}
        panels={[
          { item: PANELS[0], body: sessionsPanel },
          { item: PANELS[1], body: qaPanel },
          { item: PANELS[2], body: channelsPanel },
          { item: PANELS[3], body: healthPanel },
          { item: PANELS[4], body: segmentsPanel },
        ]}
      />
    </StudioShell>
  );
}
