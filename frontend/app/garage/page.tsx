"use client";
import { useState, useEffect, useMemo, useCallback } from "react";
import { Car, Search, Trash2, Plus, ArrowRight, X, Layers, RefreshCw, AlertTriangle } from "lucide-react";
import Link from "next/link";

import { useAuth } from "../../contexts/AuthContext";
import { apiFetch } from "../../lib/api";
import { formatApiError } from "../../lib/api_client";

interface VehicleProfile {
  id: string;
  name: string;
  vehicle_type: string;
  params: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

type Toast = { msg: string; type: "success" | "error" };

// Vehicle type metadata
// Same labels and units as /active and /quarter-car. A key without a known
// unit shows its name only; no unit is guessed.
const PARAM_META: Record<string, { label: string; unit: string }> = {
  m_s: { label: "Sprung Mass", unit: "kg" },
  m_u: { label: "Unsprung Mass", unit: "kg" },
  k_s: { label: "Spring Rate", unit: "N/m" },
  k_t: { label: "Tire Stiffness", unit: "N/m" },
  c: { label: "Damping", unit: "Ns/m" },
  MR: { label: "Motion Ratio", unit: "" },
};
function paramLabel(k: string) {
  return PARAM_META[k]?.label ?? k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
function paramUnit(k: string) { return PARAM_META[k]?.unit ?? ""; }

const VEHICLE_META: Record<string, { label: string; color: string; href: string }> = {
  QUARTER_CAR: { label: "Quarter Car (2-DOF)", color: "text-signal",          href: "/quarter-car" },
  HALF_CAR:    { label: "Half Car (4-DOF)",    color: "text-zinc-200",       href: "/half-car"    },
  FULL_CAR:    { label: "Full Car (7-DOF)",    color: "text-zinc-400",       href: "/full-car"    },
};

function SkeletonCard() {
  return (
    <div className="bg-[#111113] border border-[#1e1e1e] rounded-xl p-5 flex flex-col h-[280px] animate-pulse">
      <div className="h-5 bg-[#222] rounded w-3/4 mb-2" />
      <div className="h-3 bg-[#1a1a1a] rounded w-1/2 mb-4" />
      <div className="flex-1 bg-[#0d0d0d] rounded-lg" />
      <div className="h-4 bg-[#1a1a1a] rounded w-1/3 mt-4" />
    </div>
  );
}

export default function GarageDashboard() {
  const { user, loading: authLoading } = useAuth();
  const [profiles,     setProfiles]     = useState<VehicleProfile[]>([]);
  const [loading,      setLoading]      = useState(true);
  const [loadError,    setLoadError]    = useState<string | null>(null);
  const [searchQuery,  setSearchQuery]  = useState("");
  const [filterType,   setFilterType]   = useState("ALL");
  const [toast,        setToast]        = useState<Toast | null>(null);
  const [deletingId,   setDeletingId]   = useState<string | null>(null);

  const showToast = (msg: string, type: Toast["type"]) => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 4000);
  };

  const fetchProfiles = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await apiFetch("/api/v1/profiles/");
      if (res.ok) {
        const data = await res.json();
        setProfiles(Array.isArray(data) ? data : []);
      } else {
        const errBody = await res.json().catch(() => null);
        const msg = res.status === 401
          ? "Sign in to view your saved Garage setups."
          : (errBody?.detail ? String(errBody.detail) : formatApiError(errBody, `Failed to load profiles (${res.status})`));
        setLoadError(msg);
      }
    } catch (err) {
      const msg = formatApiError(err, "Cannot reach the API server");
      setLoadError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading) {
      fetchProfiles();
    }
  }, [authLoading, user?.user_id, fetchProfiles]);

  const deleteProfile = async (id: string) => {
    setDeletingId(id);
    try {
      const res = await apiFetch(`/api/v1/profiles/${id}`, {
        method:  "DELETE",
      });
      if (res.ok) {
        setProfiles((prev) => prev.filter((p) => p.id !== id));
        showToast("Profile deleted", "success");
      } else {
        showToast("Failed to delete profile", "error");
      }
    } catch {
      showToast("Delete request failed", "error");
    } finally {
      setDeletingId(null);
    }
  };

  // Live search + type filter — computed, no extra state needed
  const filtered = useMemo(() => {
    if (!Array.isArray(profiles)) return [];
    const q = searchQuery.trim().toLowerCase();
    return profiles.filter((p) => {
      const matchesType  = filterType === "ALL" || p.vehicle_type === filterType;
      const matchesQuery =
        !q ||
        String(p.name ?? "").toLowerCase().includes(q) ||
        String(p.vehicle_type ?? "").toLowerCase().includes(q);
      return matchesType && matchesQuery;
    });
  }, [profiles, searchQuery, filterType]);

  const typeCounts = useMemo(() => {
    if (!Array.isArray(profiles)) return { ALL: 0 };
    const c: Record<string, number> = { ALL: profiles.length };
    profiles.forEach((p) => { c[p.vehicle_type] = (c[p.vehicle_type] ?? 0) + 1; });
    return c;
  }, [profiles]);

  return (
    <div className="h-full flex flex-col pt-[44px]">
      {/* Toast */}
      {toast && (
        <div role="alert" aria-live="polite" className={`fixed top-14 right-4 z-50 flex items-center gap-3 px-4 py-3 rounded-xl
          shadow-2xl border text-sm font-medium transition-all
          ${toast.type === "success"
            ? "bg-[#12150a] border-signal/40 text-signal"
            : "bg-[#1f0a0a] border-red-800/50 text-red-300"}`}>
          {toast.msg}
          <button onClick={() => setToast(null)} aria-label="Dismiss notification" className="opacity-50 hover:opacity-100 ml-1">
            <X size={13} />
          </button>
        </div>
      )}

      <div className="flex-1 overflow-y-auto custom-scrollbar p-6 md:p-10 max-w-7xl mx-auto w-full">

        {/* Header */}
        <div className="flex flex-wrap items-start justify-between mb-8 gap-6">
          <div className="flex flex-col">
            <span className="text-xs font-bold tracking-[0.2em] text-signal uppercase mb-1">
              Fleet Management
            </span>
            <h1 className="text-4xl font-semibold tracking-tight text-white">Vehicle Garage</h1>
            <p className="text-zinc-300 text-sm mt-1.5">
              {profiles.length} saved configuration{profiles.length !== 1 ? "s" : ""} · Click any card to load it into the simulator
            </p>
          </div>

          {/* Search + filter + refresh */}
          <div className="flex items-center gap-3 flex-shrink-0">
            <button
              type="button"
              onClick={fetchProfiles}
              disabled={loading}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#111113] border border-[#27272a] text-xs font-semibold text-zinc-200 hover:border-signal/60 hover:text-white disabled:opacity-50 transition-colors"
            >
              <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
              Refresh
            </button>
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
              <input
                type="text"
                aria-label="Search setups"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search setups…"
                className="bg-[#111113] border border-[#1e1e1e] text-sm rounded-xl pl-9 pr-9 py-2
                  text-white focus:outline-none focus:border-signal/60 focus:ring-1
                  focus:ring-signal/15 w-64 placeholder:text-zinc-400 transition-all"
              />
              {searchQuery && (
                <button onClick={() => setSearchQuery("")}
                  aria-label="Clear search"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-400 hover:text-zinc-200">
                  <X size={13} />
                </button>
              )}
            </div>
            <Link href="/quarter-car"
              className="flex items-center gap-1.5 px-4 py-2 bg-signal text-carbon text-xs font-bold
                rounded-xl hover:brightness-110 transition-all">
              <Plus size={14} /> New Setup
            </Link>
          </div>
        </div>

        {loadError && (
          <div role="alert" className="mb-6 flex items-center justify-between gap-3 rounded-xl border border-white/25 bg-white/5 px-4 py-3 text-sm text-zinc-200">
            <div className="flex items-center gap-2.5">
              <AlertTriangle size={16} className="text-zinc-200 shrink-0" />
              <span>{loadError}</span>
            </div>
            <button
              type="button"
              onClick={fetchProfiles}
              className="px-3 py-1 rounded-lg bg-signal text-carbon text-xs font-bold shrink-0 hover:brightness-110"
            >
              Retry
            </button>
          </div>
        )}

        {/* Type filter pills */}
        {!loading && profiles.length > 0 && (
          <div className="flex gap-2 mb-6">
            {["ALL", "QUARTER_CAR", "HALF_CAR", "FULL_CAR"].map((type) => {
              const count = typeCounts[type] ?? 0;
              if (type !== "ALL" && count === 0) return null;
              const meta = VEHICLE_META[type];
              return (
                <button key={type} onClick={() => setFilterType(type)}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-all border ${
                    filterType === type
                      ? "bg-signal text-carbon border-signal"
                      : "bg-[#111113] border-[#1e1e1e] text-gray-400 hover:text-gray-200"
                  }`}>
                  {meta?.label ?? "All Types"} <span className="opacity-60 ml-1">({count})</span>
                </button>
              );
            })}
          </div>
        )}

        {/* Loading state */}
        {loading && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1, 2, 3, 4, 5, 6].map((i) => <SkeletonCard key={i} />)}
          </div>
        )}

        {/* Empty state — never shown while a load error is on screen (SL-06) */}
        {!loading && !loadError && profiles.length === 0 && (
          <div className="flex flex-col items-center justify-center h-64
            border border-dashed border-[#252525] rounded-xl bg-[#0d0d0f] text-gray-400">
            <Car size={48} className="mb-4 opacity-20" />
            <h2 className="text-xl font-medium text-white mb-2">Your Garage is Empty</h2>
            <p className="mb-6 text-sm text-center max-w-sm">
              Save a vehicle configuration from any simulation module to store and reload it here.
            </p>
            <Link href="/quarter-car"
              className="px-4 py-2 bg-signal text-carbon font-bold rounded-xl flex items-center gap-2 hover:brightness-110 transition-all">
              <Plus size={16} /> Create Your First Setup
            </Link>
          </div>
        )}

        {/* No search results */}
        {!loading && profiles.length > 0 && filtered.length === 0 && (
          <div className="flex flex-col items-center justify-center h-48 text-gray-400">
            <Layers size={40} className="mb-3 opacity-30" />
            <p className="text-sm">No profiles match &quot;<span className="text-gray-300">{searchQuery}</span>&quot;</p>
            <button onClick={() => { setSearchQuery(""); setFilterType("ALL"); }}
              className="mt-3 text-xs text-signal hover:underline">
              Clear filters
            </button>
          </div>
        )}

        {/* Profile cards grid */}
        {!loading && filtered.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {filtered.map((p) => {
              const meta = VEHICLE_META[p.vehicle_type] ?? { label: p.vehicle_type, color: "text-gray-400", href: "/" };
              return (
                <div key={p.id}
                  className="bg-[#111113] border border-[#1e1e1e] rounded-xl p-5
                    hover:border-[#333] transition-all group flex flex-col">
                  <div className="flex justify-between items-start mb-3">
                    <div className="min-w-0 pr-2">
                      <h2 className="text-base font-bold text-white mb-0.5 truncate">{p.name}</h2>
                      <span className={`text-xs font-bold uppercase tracking-wider ${meta.color}`}>
                        {meta.label}
                      </span>
                    </div>
                    <button
                      onClick={() => deleteProfile(p.id)}
                      disabled={deletingId === p.id}
                      aria-label={`Delete setup ${p.name}`}
                      className="text-gray-400 hover:text-red-400 opacity-0 group-hover:opacity-100
                        transition-all p-1 rounded hover:bg-red-950/30 shrink-0 disabled:opacity-30">
                      {deletingId === p.id
                        ? <div className="w-4 h-4 border border-red-500 border-t-transparent rounded-full animate-spin" />
                        : <Trash2 size={14} />}
                    </button>
                  </div>

                  {/* Params preview */}
                  <div className="bg-black/40 rounded-lg p-3 border border-white/5 overflow-hidden mb-3">
                    <div className="grid grid-cols-1 gap-y-1.5">
                      {Object.entries(p.params).slice(0, 8).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-1 min-w-0">
                          <span className="text-xs text-zinc-300">{paramLabel(k)}:</span>
                          <span className="text-xs text-gray-300 font-mono shrink-0">{String(v)}{paramUnit(k) ? ` ${paramUnit(k)}` : ""}</span>
                        </div>
                      ))}
                      {Object.keys(p.params).length > 8 && (
                        <div className="text-xs text-zinc-300 text-center mt-1 italic">
                          +{Object.keys(p.params).length - 8} more parameters
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center justify-between">
                    <span className="text-xs text-zinc-300">
                      {new Date(p.updated_at).toLocaleDateString("en-GB", {
                        day: "numeric", month: "short", year: "numeric",
                      })}
                    </span>
                    <Link
                      href={`${meta.href}?load=${p.id}`}
                      className="flex items-center gap-1 text-xs font-bold text-gray-400
                        hover:text-signal transition-colors">
                      Load Setup <ArrowRight size={13} />
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
