"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useAuth } from "../../contexts/AuthContext";
import Link from "next/link";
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

const isEmptyLedger = (v: { total_records?: number } | null | undefined) => !!v && (v.total_records ?? 0) === 0;

// A category is a type, not a state. Colour on this page means integrity, so the
// category badges stay neutral and the integrity badge carries the accent.
const CATEGORY_NEUTRAL = {
  color: "text-zinc-200",
  bg: "bg-white/[0.06]",
  border: "border-white/10",
};

const EVENT_CATEGORIES: Record<string, { label: string; color: string; bg: string; border: string }> = {
  VEHICLE:      { label: "Vehicle",      ...CATEGORY_NEUTRAL },
  SETUP:        { label: "Setup",        ...CATEGORY_NEUTRAL },
  SIMULATION:   { label: "Simulation",   ...CATEGORY_NEUTRAL },
  OPTIMIZATION: { label: "Optimization", ...CATEGORY_NEUTRAL },
  VALIDATION:   { label: "Validation",   ...CATEGORY_NEUTRAL },
  APPROVAL:     { label: "Approval",     ...CATEGORY_NEUTRAL },
  REPORT:       { label: "Report",       ...CATEGORY_NEUTRAL },
  EXPORT:       { label: "CAE Export",   ...CATEGORY_NEUTRAL },
  SHARE:        { label: "Share",        ...CATEGORY_NEUTRAL },
  DELETION:     { label: "Deletion",     ...CATEGORY_NEUTRAL },
  ROLE:         { label: "Team / Role",  ...CATEGORY_NEUTRAL },
  SECURITY:     { label: "Security",     ...CATEGORY_NEUTRAL },
};

/**
 * Event names are long identifiers (SIMULATION_COMPLETE). On a phone the event
 * column is the one that identifies the row, so the badge wraps at the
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

function getCategoryForEvent(eventName: string): { label: string; color: string; bg: string; border: string } {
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

  return (
    <div className="min-h-full bg-black text-gray-100 pt-[44px] pb-16">
      <div className="max-w-[1560px] mx-auto px-6 py-8">
        
        {/* Header Breadcrumb & Actions */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6 pb-6 border-b border-white/[0.08]">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-signal tracking-wider uppercase mb-1">
              <ShieldCheck size={14} />
              <span>Tamper-Evident Engineering Governance</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">
              Audit & Traceability Ledger
            </h1>
            <p className="text-xs sm:text-sm text-gray-400 mt-1">
              Cryptographic hash chain verifying vehicle models, simulations, parameter commits, CAE exports, and server-verifiable authenticated sign-offs.
            </p>
          </div>

          {/* Quick Actions */}
          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={runVerification}
              disabled={verifying}
              className="flex items-center gap-2 px-3.5 py-2 bg-white/[0.06] hover:bg-white/[0.1] border border-white/10 rounded-xl text-xs font-semibold text-white transition-all disabled:opacity-50"
            >
              <RefreshCw size={13} className={verifying ? "animate-spin text-signal" : "text-gray-400"} />
              <span>{verifying ? "Verifying Hash Chain..." : "Verify Chain"}</span>
            </button>

            <button
              onClick={() => handleExport("csv")}
              className="flex items-center gap-2 px-3.5 py-2 bg-white/[0.06] hover:bg-white/[0.1] border border-white/10 rounded-xl text-xs font-semibold text-white transition-all"
            >
              <Download size={13} className="text-signal" />
              <span>Export CSV</span>
            </button>

            <button
              onClick={() => handleExport("json")}
              className="flex items-center gap-2 px-3.5 py-2 bg-signal text-carbon border border-signal rounded-xl text-xs font-bold hover:bg-[#d6f56e] transition-colors"
            >
              <FileText size={13} />
              <span>Export Verified JSON</span>
            </button>
          </div>
        </div>

        {/* Cryptographic Integrity Status Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 my-6">
          
          {/* Card 1: Chain Integrity Banner */}
          <div className={`p-5 rounded-2xl border ${
            verifyError
              ? "bg-white/[0.04] border-white/20"
              : verification === null
              ? "bg-zinc-900/40 border-zinc-700/40"
              : isEmptyLedger(verification)
              ? "bg-carbon border-white/20"
              : verification.is_valid
              ? "bg-signal/[0.06] border-signal/40"
              : "bg-red-950/20 border-red-800/40"
          }`}>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-gray-400">Chain Integrity</span>
              {verifyError ? (
                <AlertTriangle size={18} className="text-gray-200" />
              ) : verification === null ? (
                <RefreshCw size={18} className="text-zinc-400 animate-spin" />
              ) : isEmptyLedger(verification) ? (
                <Layers size={18} className="text-gray-400" />
              ) : verification.is_valid ? (
                <ShieldCheck size={18} className="text-signal" />
              ) : (
                <AlertTriangle size={18} className="text-red-400 animate-pulse" />
              )}
            </div>
            <div className={`text-xl font-bold mt-2 ${verifyError ? "text-gray-200" : verification === null || isEmptyLedger(verification) ? "text-zinc-400" : verification.is_valid ? "text-signal" : "text-red-400"}`}>
              {verifyError ? "WARNING: UNVERIFIED" : verification === null ? "VERIFYING..." : isEmptyLedger(verification) ? "No records yet" : verification.chain_integrity || (verification.is_valid ? "VALID" : "BROKEN")}
            </div>
            <p className="text-xs text-gray-400 mt-1">
              {verifyError
                ? verifyError
                : verification === null
                ? "Checking sequential SHA-256 blocks..."
                : isEmptyLedger(verification)
                ? "Nothing to verify until the first event is recorded."
                : verification.is_valid
                ? "All sequential SHA-256 blocks cryptographically valid."
                : "Tamper or sequence break detected in ledger."}
            </p>
          </div>

          {/* Card 2: Total Blocks */}
          <div className="p-5 rounded-2xl bg-[#111113] border border-white/[0.08]">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-gray-400">Ledger Depth</span>
              <Layers size={16} className="text-signal" />
            </div>
            <div className="text-xl font-bold text-white mt-2">
              {verification?.total_records ?? logs.length} Blocks
            </div>
            <p className="text-xs text-gray-400 mt-1">
              {verification?.scope?.interleaved_records
                ? `${verification.scope.interleaved_records} sequence numbers between your records belong to other accounts.`
                : "Strictly monotonic sequence numbers."}
            </p>
          </div>

          {/* Card 3: Head Hash */}
          <div className="p-5 rounded-2xl bg-[#111113] border border-white/[0.08]">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-gray-400">Chain Head Hash</span>
              <Key size={16} className="text-gray-400" />
            </div>
            <div className="text-xs font-mono text-gray-300 mt-2 truncate flex items-center justify-between gap-2 bg-black/40 px-2.5 py-1.5 rounded-lg border border-white/5">
              <span className="truncate">{verification?.head_hash || (logs[0]?.hash ?? "GENESIS")}</span>
              <button
                onClick={() => handleCopy(verification?.head_hash || (logs[0]?.hash ?? "GENESIS"))}
                className="text-zinc-400 hover:text-white shrink-0"
              >
                {copiedHash === (verification?.head_hash || logs[0]?.hash) ? (
                  <CheckCircle2 size={12} className="text-signal" />
                ) : (
                  <Copy size={12} />
                )}
              </button>
            </div>
            <p className="text-xs text-gray-400 mt-1">
              H_n = SHA256(H_n-1 || Canonical)
            </p>
          </div>

          {/* Card 4: Verified Timestamp */}
          <div className="p-5 rounded-2xl bg-[#111113] border border-white/[0.08]">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-gray-400">Last Verified</span>
              <Clock size={16} className="text-gray-400" />
            </div>
            <div className="text-sm font-semibold text-white mt-2 truncate">
              {verification?.verified_at ? new Date(verification.verified_at).toLocaleTimeString() : "Just now"}
            </div>
            <p className="text-xs text-gray-400 mt-1 truncate">
              {verification?.verified_at ? new Date(verification.verified_at).toLocaleDateString("en-GB") : "Current Session"}
            </p>
          </div>

        </div>

        {/* Filter Bar */}
        <div className="bg-[#111113] border border-white/[0.08] rounded-2xl p-4 mb-6 flex flex-wrap items-center gap-4">
          
          {/* Search Input */}
          <div className="flex-1 min-w-[240px] relative">
            <Search size={14} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-zinc-400" />
            <input
              type="text"
              placeholder="Search by event, artifact, IP, hash, or actor..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full bg-[#0b0b0d] border border-white/10 rounded-xl pl-9 pr-3.5 py-2 text-xs text-white placeholder:text-zinc-300 focus:outline-none focus:border-signal/60 transition-all"
            />
          </div>

          {/* Event Category Dropdown */}
          <div className="flex items-center gap-2">
            <Filter size={13} className="text-zinc-400" />
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="bg-[#0b0b0d] border border-white/10 rounded-xl px-3 py-2 text-xs text-gray-300 focus:outline-none focus:border-signal/60"
            >
              <option value="ALL">All Categories</option>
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
              <option value="TEAM / ROLE">Team & Roles</option>
              <option value="SECURITY">Security / Auth</option>
            </select>
          </div>

          {/* Time Range Selector */}
          <div className="flex items-center gap-2">
            <Calendar size={13} className="text-zinc-400" />
            <select
              value={timeRange}
              onChange={(e) => setTimeRange(e.target.value)}
              className="bg-[#0b0b0d] border border-white/10 rounded-xl px-3 py-2 text-xs text-gray-300 focus:outline-none focus:border-signal/60"
            >
              <option value="ALL">All Time</option>
              <option value="24H">Last 24 Hours</option>
              <option value="7D">Last 7 Days</option>
              <option value="30D">Last 30 Days</option>
            </select>
          </div>

          {/* Artifact Filter */}
          <input
            type="text"
            placeholder="Filter artifact (e.g. RUN-000183)..."
            value={artifactFilter}
            onChange={(e) => setArtifactFilter(e.target.value)}
            className="w-48 bg-[#0b0b0d] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder:text-zinc-300 focus:outline-none focus:border-signal/60 transition-all"
          />

          {(searchQuery || selectedCategory !== "ALL" || timeRange !== "ALL" || artifactFilter) && (
            <button
              onClick={() => {
                setSearchQuery("");
                setSelectedCategory("ALL");
                setTimeRange("ALL");
                setArtifactFilter("");
              }}
              className="text-xs text-zinc-400 hover:text-white underline px-1"
            >
              Reset
            </button>
          )}

        </div>

        {/* Audit Ledger Table */}
        <div className="bg-[#111113] border border-white/[0.08] rounded-2xl overflow-hidden shadow-2xl">
          
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-white/[0.08] bg-white/[0.02] text-gray-400 font-semibold uppercase tracking-wider text-xs">
                  <th className="py-3 px-1.5 sm:px-4 w-10 sm:w-16 text-center">
                    <span className="sm:hidden">Seq</span>
                    <span className="hidden sm:inline">Seq #</span>
                  </th>
                  <th className="py-3 px-1.5 sm:px-4">
                    <span className="sm:hidden">Time</span>
                    <span className="hidden sm:inline">Timestamp (UTC)</span>
                  </th>
                  <th className="py-3 px-1.5 sm:px-4">
                    <span className="sm:hidden">Event</span>
                    <span className="hidden sm:inline">Event Type</span>
                  </th>
                  <th className="py-3 px-2 sm:px-4 hidden sm:table-cell">Actor</th>
                  <th className="py-3 px-2 sm:px-4 hidden sm:table-cell">Artifact</th>
                  <th className="py-3 px-2 sm:px-4 hidden sm:table-cell">Previous Hash</th>
                  <th className="py-3 px-2 sm:px-4 hidden sm:table-cell">Record Hash</th>
                  <th className="py-3 px-1.5 sm:px-4 text-center">Integrity</th>
                  <th className="py-3 px-1.5 sm:px-4 text-right">
                    <span className="hidden sm:inline">Details</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.04]">
                {loading ? (
                  <tr>
                    <td colSpan={9} className="py-12 text-center text-zinc-400">
                      <RefreshCw size={20} className="animate-spin mx-auto text-signal mb-2" />
                      Loading tamper-evident ledger...
                    </td>
                  </tr>
                ) : filteredLogs.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="py-12 text-center text-zinc-400">
                      No matching audit records found.
                    </td>
                  </tr>
                ) : (
                  filteredLogs.map((entry) => {
                    const cat = getCategoryForEvent(entry.event);
                    return (
                      <tr key={entry.id} className="hover:bg-white/[0.02] transition-colors group">
                        
                        {/* Sequence Number */}
                        <td className="py-3.5 px-1.5 sm:px-4 text-center font-mono font-bold text-gray-400">
                          #{entry.sequence_number}
                        </td>

                        {/* Timestamp */}
                        <td className="py-3.5 px-1.5 sm:px-4 font-mono text-gray-300 text-xs whitespace-nowrap">
                          <span className="sm:hidden">
                            {entry.timestamp ? new Date(entry.timestamp).toISOString().slice(11, 19) : "—"}
                          </span>
                          <span className="hidden sm:inline">
                            {entry.timestamp ? new Date(entry.timestamp).toISOString().replace("T", " ").replace("Z", "") : "—"}
                          </span>
                        </td>

                        {/* Event Category Badge */}
                        <td className="py-3.5 px-1.5 sm:px-4 max-w-[112px] sm:max-w-none">
                          <span className={`inline-flex items-start gap-1 px-2 sm:px-2.5 py-0.5 rounded-xl text-xs font-semibold border text-left leading-tight ${cat.bg} ${cat.color} ${cat.border}`}>
                            <span className="min-w-0">{eventNameWithBreaks(entry.event)}</span>
                          </span>
                        </td>

                        {/* Actor */}
                        <td className="py-3.5 px-1.5 sm:px-4 font-mono text-gray-300 text-xs max-w-[140px] truncate hidden sm:table-cell">
                          <div className="truncate text-white font-medium">{entry.user_id || "system"}</div>
                          <div className="text-xs text-zinc-400">{entry.ip || "127.0.0.1"}</div>
                        </td>

                        {/* Artifact */}
                        <td className="py-3.5 px-1.5 sm:px-4 font-mono text-gray-300 text-xs max-w-[150px] truncate hidden sm:table-cell">
                          {entry.artifact_id ? (
                            <span className="text-signal bg-carbon px-1.5 py-0.5 rounded border border-signal/20">
                              {entry.artifact_id}
                            </span>
                          ) : (
                            <span className="text-zinc-300">—</span>
                          )}
                        </td>

                        {/* Previous Hash */}
                        <td className="py-3.5 px-1.5 sm:px-4 font-mono text-xs text-zinc-400 max-w-[120px] truncate hidden sm:table-cell">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate">{entry.previous_hash || "GENESIS"}</span>
                            <button
                              onClick={() => handleCopy(entry.previous_hash || "GENESIS")}
                              className="text-zinc-300 hover:text-white opacity-0 group-hover:opacity-100 transition-opacity"
                            >
                              <Copy size={10} />
                            </button>
                          </div>
                        </td>

                        {/* Record Hash */}
                        <td className="py-3.5 px-1.5 sm:px-4 font-mono text-xs text-gray-300 max-w-[120px] truncate hidden sm:table-cell">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate">{entry.hash}</span>
                            <button
                              onClick={() => handleCopy(entry.hash)}
                              className="text-zinc-300 hover:text-white opacity-0 group-hover:opacity-100 transition-opacity"
                            >
                              <Copy size={10} />
                            </button>
                          </div>
                        </td>

                        {/* Integrity Badge - the one place colour carries meaning on this page */}
                        <td className="py-3.5 px-1.5 sm:px-4 text-center whitespace-nowrap">
                          {verification === null ? (
                            <span className="inline-flex items-center gap-1 text-xs font-bold text-zinc-300 bg-white/[0.06] px-2 py-0.5 rounded-full border border-white/10">
                              <ShieldCheck size={11} /> UNCHECKED
                            </span>
                          ) : verification.is_valid ? (
                            <span className="inline-flex items-center gap-1 text-xs font-bold text-signal bg-signal/10 px-2 py-0.5 rounded-full border border-signal/30">
                              <ShieldCheck size={11} /> VALID
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs font-bold text-red-400 bg-red-950/30 px-2 py-0.5 rounded-full border border-red-800/30">
                              <AlertTriangle size={11} /> INVALID
                            </span>
                          )}
                        </td>

                        {/* Inspect Button */}
                        <td className="py-3.5 px-1.5 sm:px-4 text-right whitespace-nowrap">
                          <button
                            onClick={() => setSelectedEntry(entry)}
                            aria-label={`Inspect sequence ${entry.sequence_number}`}
                            className="px-2.5 py-1 text-xs font-semibold text-gray-400 hover:text-white hover:bg-white/10 rounded-lg transition-colors inline-flex items-center gap-1"
                          >
                            <span className="hidden sm:inline">Inspect</span>
                            <ChevronRight size={12} />
                          </button>
                        </td>

                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* Table Footer */}
          <div className="py-3 px-4 sm:px-6 border-t border-white/[0.08] bg-white/[0.01] flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between text-xs text-zinc-400">
            <span className="min-w-0">Showing {filteredLogs.length} of {logs.length} audit entries</span>
            <span className="min-w-0 sm:text-right">Tamper-Evident Hash Chain Architecture &middot; RFC 8785 Canonical JSON</span>
          </div>

        </div>

        {/* Modal / Drawer for Event Inspection */}
        {selectedEntry && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in duration-150">
            <div className="bg-[#0e0e11] border border-white/10 rounded-2xl w-full max-w-2xl max-h-[85vh] flex flex-col shadow-2xl overflow-hidden">
              
              {/* Modal Header */}
              <div className="p-5 border-b border-white/10 flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-carbon border border-signal/30 flex items-center justify-center text-signal font-bold text-xs">
                    #{selectedEntry.sequence_number}
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-white">{selectedEntry.event}</h3>
                    <p className="text-xs text-gray-400">{selectedEntry.timestamp}</p>
                  </div>
                </div>
                <button
                  onClick={() => setSelectedEntry(null)}
                  className="p-1.5 rounded-lg text-gray-400 hover:text-white hover:bg-white/10 transition-colors"
                >
                  <X size={16} />
                </button>
              </div>

              {/* Modal Body */}
              <div className="p-6 overflow-y-auto space-y-5 text-xs">
                
                {/* Cryptographic Linkage Block */}
                <div className="p-4 bg-black/40 border border-white/5 rounded-xl space-y-2 font-mono">
                  <div className="text-gray-400 text-xs uppercase tracking-wider font-bold">Cryptographic Linkage</div>
                  <div className="text-xs">
                    <span className="text-zinc-400">Previous Hash (H_{selectedEntry.sequence_number - 1}):</span>
                    <div className="text-gray-300 truncate mt-0.5">{selectedEntry.previous_hash || "GENESIS"}</div>
                  </div>
                  <div className="text-xs pt-1">
                    <span className="text-zinc-400">Block Hash (H_{selectedEntry.sequence_number}):</span>
                    <div className="text-signal truncate mt-0.5 font-bold">{selectedEntry.hash}</div>
                  </div>
                  <div className="text-xs text-zinc-400 pt-1 border-t border-white/5">
                    H_{selectedEntry.sequence_number} = SHA256(H_{selectedEntry.sequence_number - 1} || Canonical(Event_{selectedEntry.sequence_number}))
                  </div>
                </div>

                {/* Canonical Event Payload (RFC 8785) */}
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="font-bold text-gray-300">Canonical Event Envelope (RFC 8785)</span>
                    <button
                      onClick={() => handleCopy(selectedEntry.canonical_event || JSON.stringify(selectedEntry, null, 2))}
                      className="text-gray-400 hover:text-white text-xs flex items-center gap-1"
                    >
                      <Copy size={11} /> Copy Envelope
                    </button>
                  </div>
                  <pre className="bg-black/60 border border-white/5 rounded-xl p-3 font-mono text-xs text-gray-300 overflow-x-auto max-h-48 custom-scrollbar">
                    {selectedEntry.canonical_event || JSON.stringify(selectedEntry, null, 2)}
                  </pre>
                </div>

                {/* Event Metadata */}
                <div>
                  <span className="font-bold text-gray-300 block mb-1.5">Event Metadata</span>
                  <pre className="bg-black/60 border border-white/5 rounded-xl p-3 font-mono text-xs text-gray-300 overflow-x-auto max-h-48 custom-scrollbar">
                    {JSON.stringify(selectedEntry.metadata, null, 2)}
                  </pre>
                </div>

                {/* Context Details */}
                <div className="grid grid-cols-2 gap-3 pt-2 text-xs">
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5">
                    <span className="text-zinc-400 block">User ID</span>
                    <span className="text-white font-mono truncate block mt-0.5">{selectedEntry.user_id}</span>
                  </div>
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5">
                    <span className="text-zinc-400 block">Artifact Reference</span>
                    <span className="text-signal font-mono truncate block mt-0.5">{selectedEntry.artifact_id || "None"}</span>
                  </div>
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5">
                    <span className="text-zinc-400 block">IP Address</span>
                    <span className="text-white font-mono block mt-0.5">{selectedEntry.ip}</span>
                  </div>
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5">
                    <span className="text-zinc-400 block">Team ID</span>
                    <span className="text-white font-mono truncate block mt-0.5">{selectedEntry.team_id || "None (Personal)"}</span>
                  </div>
                </div>

              </div>

              {/* Modal Footer */}
              <div className="p-4 border-t border-white/10 bg-white/[0.02] flex items-center justify-end">
                <button
                  onClick={() => setSelectedEntry(null)}
                  className="px-4 py-2 bg-white/10 hover:bg-white/20 text-white rounded-xl font-semibold transition-colors text-xs"
                >
                  Close
                </button>
              </div>

            </div>
          </div>
        )}

      </div>
    </div>
  );
}
