"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useAuth } from "../../contexts/AuthContext";
import Link from "next/link";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { item } from "../../components/records/items";
import {
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  Download,
  Search,
  Filter,
  Calendar,
  Key,
  Copy,
  CheckCircle2,
  ExternalLink,
  ChevronRight,
  ChevronDown,
  Layers,
  FileText,
  Activity,
  User,
  Clock,
  Sparkles,
  Lock,
  ArrowUpDown,
  X
} from "lucide-react";

interface AuditEntry {
  id: string;
  sequence_number: number;
  event: string;
  user_id: string;
  team_id: string | null;
  artifact_id: string | null;
  ip: string;
  timestamp: string;
  previous_hash: string;
  hash: string;
  metadata: Record<string, any>;
  canonical_event?: string;
}

interface VerificationResult {
  chain_integrity: string;
  is_valid: boolean;
  total_records: number;
  head_hash: string | null;
  error_details: Record<string, any> | null;
  verified_at: string;
  /** What the verification covered: rows read, sequence span, other accounts' rows in between. */
  scope?: {
    kind?: string;
    records?: number;
    sequence_span?: [number, number];
    interleaved_records?: number;
    sequence_spaces?: Record<string, { status?: string; records?: number }>;
  } | null;
}

const EVENT_CATEGORIES: Record<string, { label: string }> = {
  VEHICLE: { label: "Vehicle" },
  SETUP: { label: "Setup" },
  SIMULATION: { label: "Simulation" },
  OPTIMIZATION: { label: "Optimization" },
  VALIDATION: { label: "Validation" },
  APPROVAL: { label: "Approval" },
  REPORT: { label: "Report" },
  EXPORT: { label: "CAE Export" },
  SHARE: { label: "Share" },
  DELETION: { label: "Deletion" },
  ROLE: { label: "Team / Role" },
  SECURITY: { label: "Security" },
};

const PANELS = [item("audit.panel.ledger", "Audit ledger", "panel", 1)];
const INVENTORY = [
  item("audit.number.blocks", "Ledger depth", "number", 1),
  item("audit.number.showing", "Entries shown", "number", 1),
  item("audit.number.verified", "Last verified", "number", 1),
  item("audit.number.categories", "Entries by category", "number", 2),
  item("audit.action.verify", "Verify chain", "action", 1),
  item("audit.action.csv", "Export CSV", "action", 1),
  item("audit.action.json", "Export verified JSON", "action", 1),
  item("audit.control.filters", "Search and filters", "control", 1),
  item("audit.detail.inspect", "Inspect an entry (canonical envelope, metadata)", "detail", 2),
  ...PANELS,
];

/**
 * Event names are long identifiers (SIMULATION_COMPLETE). The badge wraps at the
 * underscores rather than truncating the name into an ambiguous stub.
 */
function eventNameWithBreaks(eventName: string) {
  const parts = eventName.split("_");
  return parts.map((part, i) => (
    <span key={i}>
      {part}
      {i < parts.length - 1 ? "_" : ""}
      {i < parts.length - 1 ? <wbr /> : null}
    </span>
  ));
}

function getCategoryForEvent(eventName: string): { label: string } {
  const upper = eventName.toUpperCase();
  if (upper.includes("VEHICLE")) return EVENT_CATEGORIES.VEHICLE;
  if (upper.includes("SETUP") || upper.includes("PROPOSAL")) return EVENT_CATEGORIES.SETUP;
  if (upper.includes("SIMULATION") || upper.includes("RUN")) return EVENT_CATEGORIES.SIMULATION;
  if (upper.includes("OPTIMIZ")) return EVENT_CATEGORIES.OPTIMIZATION;
  if (upper.includes("VALIDAT") || upper.includes("VNV")) return EVENT_CATEGORIES.VALIDATION;
  if (upper.includes("APPROV") || upper.includes("SIGN")) return EVENT_CATEGORIES.APPROVAL;
  if (upper.includes("REPORT") && !upper.includes("SHARE")) return EVENT_CATEGORIES.REPORT;
  if (upper.includes("EXPORT")) return EVENT_CATEGORIES.EXPORT;
  if (upper.includes("SHARE")) return EVENT_CATEGORIES.SHARE;
  if (upper.includes("DELETE") || upper.includes("REVOKE")) return EVENT_CATEGORIES.DELETION;
  if (upper.includes("ROLE") || upper.includes("TEAM")) return EVENT_CATEGORIES.ROLE;
  return EVENT_CATEGORIES.SECURITY;
}

export default function AuditPage() {
  const { user, fetchWithAuth } = useAuth();
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [verification, setVerification] = useState<VerificationResult | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [selectedEntry, setSelectedEntry] = useState<AuditEntry | null>(null);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("ALL");
  const [timeRange, setTimeRange] = useState("ALL");
  const [artifactFilter, setArtifactFilter] = useState("");
  const layers = useStudioLayers("audit");
  const deck = usePanelDeck(layers, PANELS);

  const loadAuditData = async () => {
    setLoading(true);
    try {
      const res = await fetchWithAuth("/api/v1/audit/logs?limit=200");
      if (res.ok) {
        const data = await res.json();
        setLogs(Array.isArray(data) ? data : []);
      }
    } catch (e) {
      console.error("Failed to load audit logs:", e);
    } finally {
      setLoading(false);
    }
  };

  const runVerification = async () => {
    setVerifying(true);
    setVerifyError(null);
    try {
      const res = await fetchWithAuth("/api/v1/audit/verify");
      if (res.ok) {
        const result = await res.json();
        setVerification(result);
      } else if (res.status === 403) {
        // Permission failure is NOT evidence of ledger tampering.
        setVerifyError("Insufficient permissions to verify the audit ledger (HTTP 403).");
      } else {
        setVerifyError(`Ledger verification unavailable (HTTP ${res.status}).`);
      }
    } catch (e) {
      console.error("Failed to verify audit chain:", e);
      setVerifyError("Ledger verification request failed (network or server error).");
    } finally {
      setVerifying(false);
    }
  };

  useEffect(() => {
    loadAuditData();
    runVerification();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleCopy = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedHash(text);
    setTimeout(() => setCopiedHash(null), 2000);
  };

  const handleExport = async (format: "csv" | "json") => {
    try {
      const res = await fetchWithAuth(`/api/v1/audit/export?format=${format}`);
      if (!res.ok) return;
      if (format === "csv") {
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `suspensionlab_audit_ledger_${Date.now()}.csv`;
        a.click();
      } else {
        const data = await res.json();
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `suspensionlab_audit_bundle_${Date.now()}.json`;
        a.click();
      }
    } catch (e) {
      console.error("Export failed:", e);
    }
  };

  // Filtered logs
  const filteredLogs = useMemo(() => {
    return logs.filter((log) => {
      // 1. Text Search
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchesEvent = log.event.toLowerCase().includes(q);
        const matchesArtifact = log.artifact_id?.toLowerCase().includes(q);
        const matchesIp = log.ip?.toLowerCase().includes(q);
        const matchesUser = log.user_id?.toLowerCase().includes(q);
        const matchesHash = log.hash?.toLowerCase().includes(q);
        if (!matchesEvent && !matchesArtifact && !matchesIp && !matchesUser && !matchesHash) {
          return false;
        }
      }

      // 2. Category Filter
      if (selectedCategory !== "ALL") {
        const cat = getCategoryForEvent(log.event);
        if (cat.label.toUpperCase() !== selectedCategory) {
          return false;
        }
      }

      // 3. Artifact Filter
      if (artifactFilter.trim() && !log.artifact_id?.toLowerCase().includes(artifactFilter.toLowerCase())) {
        return false;
      }

      // 4. Time Range Filter
      if (timeRange !== "ALL" && log.timestamp) {
        const logDate = new Date(log.timestamp).getTime();
        const now = Date.now();
        if (timeRange === "24H" && now - logDate > 24 * 3600 * 1000) return false;
        if (timeRange === "7D" && now - logDate > 7 * 24 * 3600 * 1000) return false;
        if (timeRange === "30D" && now - logDate > 30 * 24 * 3600 * 1000) return false;
      }

      return true;
    });
  }, [logs, searchQuery, selectedCategory, timeRange, artifactFilter]);

  const headHash = verification?.head_hash || logs[0]?.hash || "";
  const catCounts = logs.reduce<Record<string, number>>((acc, l) => {
    const k = getCategoryForEvent(l.event).label;
    acc[k] = (acc[k] ?? 0) + 1;
    return acc;
  }, {});
  const col = Object.entries(catCounts).map(([label, n]) => ({ label, value: String(n) }));
  const numbers: CockpitNumber[] = [
    { id: "audit.number.blocks", label: "Ledger depth", value: String(verification?.total_records ?? logs.length), unit: "blocks", tone: "plain" },
    { id: "audit.number.showing", label: "Entries shown", value: `${filteredLogs.length} / ${logs.length}` },
    ...(verification?.verified_at ? [{ id: "audit.number.verified", label: "Last verified", value: new Date(verification.verified_at).toLocaleTimeString() }] : []),
  ];
  const inp = "w-full rounded border border-hairline bg-carbon px-3 py-2 text-xs text-white placeholder:text-gray-500 focus:border-signal focus:outline-none";
  const th = "px-3 py-2";
  const copyBtn = (t: string) => (
    <button aria-label="Copy hash" onClick={() => handleCopy(t)} className="shrink-0 text-gray-400 hover:text-white">
      {copiedHash === t ? <CheckCircle2 size={11} className="text-signal" /> : <Copy size={11} />}
    </button>
  );

  const ledgerPanel = (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-hairline text-xs font-semibold uppercase tracking-wider text-gray-400">
              <th className={`${th} text-center`}>Seq #</th><th className={th}>Timestamp (UTC)</th><th className={th}>Event type</th><th className={th}>Actor</th><th className={th}>Artifact</th><th className={th}>Previous hash</th><th className={th}>Record hash</th><th className={`${th} text-center`}>Integrity</th><th className={`${th} text-right`}>Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {loading ? (
              <tr><td colSpan={9} className="py-10 text-center text-gray-400"><RefreshCw size={18} className="mx-auto mb-2 animate-spin text-signal" />Loading tamper-evident ledger...</td></tr>
            ) : filteredLogs.length === 0 ? (
              <tr><td colSpan={9} className="py-10 text-center text-gray-400">No matching audit records found.</td></tr>
            ) : (
              filteredLogs.map((entry) => (
                <tr key={entry.id} className="hover:bg-white/[0.02]">
                  <td className="px-3 py-2.5 text-center font-mono font-bold text-gray-400">#{entry.sequence_number}</td>
                  <td className="whitespace-nowrap px-3 py-2.5 font-mono text-gray-300">{entry.timestamp ? new Date(entry.timestamp).toISOString().replace("T", " ").replace("Z", "") : ""}</td>
                  <td className="whitespace-nowrap px-3 py-2.5"><span className="inline-flex rounded border border-hairline px-2 py-0.5 font-semibold text-gray-100">{eventNameWithBreaks(entry.event)}</span></td>
                  <td className="max-w-[140px] px-3 py-2.5 font-mono">
                    <div className="truncate font-medium text-white">{entry.user_id}</div>
                    {entry.ip && <div className="text-gray-400">{entry.ip}</div>}
                  </td>
                  <td className="max-w-[150px] truncate px-3 py-2.5 font-mono">
                    {entry.artifact_id && <span className="rounded border border-signal/30 bg-signal/10 px-1.5 py-0.5 text-signal">{entry.artifact_id}</span>}
                  </td>
                  <td className="max-w-[120px] px-3 py-2.5 font-mono text-gray-400">
                    {entry.previous_hash && <div className="flex items-center gap-1.5"><span className="truncate">{entry.previous_hash}</span>{copyBtn(entry.previous_hash)}</div>}
                  </td>
                  <td className="max-w-[120px] px-3 py-2.5 font-mono text-gray-300">
                    <div className="flex items-center gap-1.5"><span className="truncate">{entry.hash}</span>{copyBtn(entry.hash)}</div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-center">
                    {verification === null ? (
                      <span className="inline-flex items-center gap-1 rounded border border-white/10 bg-white/[0.06] px-2 py-0.5 text-xs font-bold text-zinc-300"><ShieldCheck size={11} /> UNCHECKED</span>
                    ) : verification.is_valid ? (
                      <span className="inline-flex items-center gap-1 rounded border border-signal/30 bg-signal/10 px-2 py-0.5 text-xs font-bold text-signal"><ShieldCheck size={11} /> VALID</span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded border border-red-800/30 bg-red-950/30 px-2 py-0.5 text-xs font-bold text-red-400"><AlertTriangle size={11} /> INVALID</span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-right">
                    <button onClick={() => setSelectedEntry(entry)} className="inline-flex items-center gap-1 rounded px-2 py-1 font-semibold text-gray-300 hover:bg-white/10 hover:text-white">
                      Inspect <ChevronRight size={12} />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex flex-col justify-between gap-1 border-t border-hairline pt-2 text-xs text-gray-400 sm:flex-row">
        <span>Showing {filteredLogs.length} of {logs.length} audit entries</span>
        <span>Tamper-evident hash chain, RFC 8785 canonical JSON</span>
      </div>
    </div>
  );

  const emptyLedger = !!verification && verification.total_records === 0;
  const vStatus = verifyError || emptyLedger ? "NOT_RUN" : verification === null ? (verifying ? "RUNNING" : "NOT_RUN") : verification.is_valid ? "PASS" : "FAIL";
  const vLabel = verifyError ? "Unverified" : emptyLedger ? "No records yet" : verification === null ? "Verifying" : verification.chain_integrity || (verification.is_valid ? "Valid" : "Broken");

  return (
    <StudioShell
      pageId="audit"
      title="Audit and Traceability Ledger"
      subtitle="Cryptographic hash chain over vehicle models, simulations, parameter commits, CAE exports and authenticated sign-offs."
      status={verification ? { label: emptyLedger ? "No records yet" : verification.is_valid ? "Chain valid" : "Chain broken", tone: emptyLedger ? "idle" : verification.is_valid ? "ok" : "bad" } : { label: verifyError ? "Unverified" : "Verifying", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: verifying ? "Verifying..." : "Verify chain", onClick: runVerification, loading: verifying }}
      secondaryActions={
        <>
          <button onClick={() => handleExport("csv")} className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal"><Download size={12} /> Export CSV</button>
          <button onClick={() => handleExport("json")} className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal"><FileText size={12} /> Export verified JSON</button>
        </>
      }
      leftCards={
        <>
          <VerdictRail
            status={vStatus}
            statusLabel={vLabel}
            heroes={verification && !emptyLedger ? [{ label: "Blocks verified", value: String(verification.total_records) }] : []}
          >
            <p className="text-xs text-gray-400">
              {verifyError ? verifyError : verification === null ? "Checking sequential SHA-256 blocks..." : emptyLedger ? "Nothing to verify until the first event is recorded." : verification.is_valid ? (verification.scope?.interleaved_records ? `All sequential SHA-256 blocks are cryptographically valid. ${verification.scope.interleaved_records} sequence numbers between your records belong to other accounts.` : "All sequential SHA-256 blocks are cryptographically valid.") : "Tamper or sequence break detected in the ledger."}
            </p>
            {headHash && (
              <div className="mt-2">
                <div className="text-xs uppercase tracking-wider text-gray-400">Chain head hash</div>
                <div className="mt-1 flex items-center justify-between gap-2 rounded border border-hairline bg-black/40 px-2 py-1.5 font-mono text-xs text-gray-300">
                  <span className="truncate">{headHash}</span>{copyBtn(headHash)}
                </div>
                <div className="mt-1 text-xs text-gray-500">H_n = SHA256(H_n-1 || Canonical)</div>
              </div>
            )}
          </VerdictRail>
          <StudioCard title="Search and filters" testId="audit-filters">
            <div className="space-y-2">
              <div className="relative">
                <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input type="text" aria-label="Search ledger" placeholder="Event, artifact, IP, hash or actor" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} className={`${inp} pl-8`} />
              </div>
              <select aria-label="Event category" value={selectedCategory} onChange={(e) => setSelectedCategory(e.target.value)} className={inp}>
                <option value="ALL">All categories</option>
                <option value="SIMULATION">Simulations</option>
                <option value="VEHICLE">Vehicles</option>
                <option value="SETUP">Setups</option>
                <option value="OPTIMIZATION">Optimizations</option>
                <option value="VALIDATION">Validations</option>
                <option value="APPROVAL">Approvals</option>
                <option value="REPORT">Reports</option>
                <option value="CAE EXPORT">CAE Exports</option>
                <option value="SHARE">Shares</option>
                <option value="DELETION">Deletions</option>
                <option value="TEAM / ROLE">Team and roles</option>
                <option value="SECURITY">Security / Auth</option>
              </select>
              <select aria-label="Time range" value={timeRange} onChange={(e) => setTimeRange(e.target.value)} className={inp}>
                <option value="ALL">All time</option>
                <option value="24H">Last 24 hours</option>
                <option value="7D">Last 7 days</option>
                <option value="30D">Last 30 days</option>
              </select>
              <input type="text" aria-label="Artifact filter" placeholder="Artifact (e.g. RUN-000183)" value={artifactFilter} onChange={(e) => setArtifactFilter(e.target.value)} className={inp} />
              {(searchQuery || selectedCategory !== "ALL" || timeRange !== "ALL" || artifactFilter) && (
                <button onClick={() => { setSearchQuery(""); setSelectedCategory("ALL"); setTimeRange("ALL"); setArtifactFilter(""); }} className="text-xs text-gray-300 underline hover:text-white">Reset filters</button>
              )}
            </div>
          </StudioCard>
        </>
      }
      numbersColumn={col.length ? { rows: col, title: "Entries by category" } : undefined}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <PanelDeck layers={layers} deck={deck} panels={[{ item: PANELS[0], body: ledgerPanel }]} />
      {selectedEntry && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded border border-hairline bg-panel">
            <div className="flex items-center justify-between border-b border-hairline p-4">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 min-w-8 items-center justify-center rounded border border-signal/40 bg-signal/10 px-1 text-xs font-bold text-signal">#{selectedEntry.sequence_number}</div>
                <div><h3 className="text-sm font-bold text-white">{selectedEntry.event}</h3><p className="text-xs text-gray-400">{selectedEntry.timestamp}</p></div>
              </div>
              <button aria-label="Close" onClick={() => setSelectedEntry(null)} className="rounded p-1.5 text-gray-400 hover:bg-white/10 hover:text-white"><X size={16} /></button>
            </div>
            <div className="space-y-4 overflow-y-auto p-5 text-xs">
              <div className="space-y-2 rounded border border-hairline bg-black/40 p-3 font-mono">
                <div className="text-xs font-bold uppercase tracking-wider text-gray-400">Cryptographic linkage</div>
                {selectedEntry.previous_hash && <div><span className="text-gray-400">Previous hash (H_{selectedEntry.sequence_number - 1}):</span><div className="mt-0.5 break-all text-gray-300">{selectedEntry.previous_hash}</div></div>}
                <div><span className="text-gray-400">Block hash (H_{selectedEntry.sequence_number}):</span><div className="mt-0.5 break-all font-bold text-signal">{selectedEntry.hash}</div></div>
                <div className="border-t border-white/5 pt-1 text-gray-400">H_{selectedEntry.sequence_number} = SHA256(H_{selectedEntry.sequence_number - 1} || Canonical(Event_{selectedEntry.sequence_number}))</div>
              </div>
              <div>
                <div className="mb-1.5 flex items-center justify-between"><span className="font-bold text-gray-200">Canonical event envelope (RFC 8785)</span>
                  <button onClick={() => handleCopy(selectedEntry.canonical_event || JSON.stringify(selectedEntry, null, 2))} className="flex items-center gap-1 text-xs text-gray-400 hover:text-white"><Copy size={11} /> Copy envelope</button></div>
                <pre className="custom-scrollbar max-h-48 overflow-x-auto rounded border border-hairline bg-black/60 p-3 font-mono text-xs text-gray-300">{selectedEntry.canonical_event || JSON.stringify(selectedEntry, null, 2)}</pre>
              </div>
              <div>
                <span className="mb-1.5 block font-bold text-gray-200">Event metadata</span>
                <pre className="custom-scrollbar max-h-48 overflow-x-auto rounded border border-hairline bg-black/60 p-3 font-mono text-xs text-gray-300">{JSON.stringify(selectedEntry.metadata, null, 2)}</pre>
              </div>
              <div className="grid grid-cols-2 gap-3">
                {([["User ID", selectedEntry.user_id], ["Artifact reference", selectedEntry.artifact_id], ["IP address", selectedEntry.ip], ["Team ID", selectedEntry.team_id]] as [string, string | null][]).filter(([, v]) => v).map(([k, v]) => (
                  <div key={k} className="rounded border border-hairline bg-carbon p-3"><span className="block text-gray-400">{k}</span><span className="mt-0.5 block truncate font-mono text-white">{v}</span></div>
                ))}
              </div>
            </div>
            <div className="flex justify-end border-t border-hairline p-3"><button onClick={() => setSelectedEntry(null)} className="rounded border border-hairline px-4 py-2 text-xs font-semibold text-white hover:bg-white/10">Close</button></div>
          </div>
        </div>
      )}
    </StudioShell>
  );
}
