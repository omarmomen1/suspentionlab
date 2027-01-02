"use client";
import { useState, useEffect, useMemo, useCallback } from "react";
import { Car, Search, Trash2, Plus, ArrowRight, X, Layers, RefreshCw, AlertTriangle } from "lucide-react";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { useAuth } from "../../contexts/AuthContext";
import { apiFetch } from "../../lib/api";
import { formatApiError } from "../../lib/api_client";
import { GARAGE_INVENTORY as INVENTORY } from "./inventory";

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
  QUARTER_CAR: { label: "Quarter Car (2-DOF)", color: "text-gray-300", href: "/quarter-car" },
  HALF_CAR:    { label: "Half Car (4-DOF)",    color: "text-gray-300", href: "/half-car"    },
  FULL_CAR:    { label: "Full Car (7-DOF)",    color: "text-gray-300", href: "/full-car"    },
};

function SkeletonCard() {
  return (
    <div className="bg-[#111113] border border-[#1e1e1e] rounded-xl p-5 flex flex-col h-[160px] animate-pulse">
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
  const [selectedId,   setSelectedId]   = useState<string | null>(null);
  const [loadedAt,     setLoadedAt]     = useState<string | null>(null);
  const layers = useStudioLayers("garage");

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
        setLoadedAt(new Date().toISOString().slice(0, 16).replace("T", " "));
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

  const selected = filtered.find((p) => p.id === selectedId) ?? filtered[0] ?? null;
  const latest = profiles.length ? profiles.reduce((a, b) => (new Date(b.updated_at) > new Date(a.updated_at) ? b : a)) : null;
  const typeKeys = Object.keys(typeCounts).filter((k) => k !== "ALL");
  /**
   * A saved setup with no timestamp was rendering as "1 Jan 1970": an epoch zero is a missing
   * value, not a date, and printing one makes the page look broken. Anything unparseable or
   * before this product existed returns null, and the caller omits the cell instead.
   */
  const fmtDate = (iso: string): string | null => {
    if (!iso) return null;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime()) || d.getUTCFullYear() < 2020) return null;
    return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  };

  const router = useRouter();
  const numbers: CockpitNumber[] = loading || loadError ? [] : [
    { id: "garage.number.saved", label: "Saved setups", value: String(profiles.length) },
    { id: "garage.number.shown", label: "Shown", value: String(filtered.length), tone: "plain" },
    { id: "garage.number.types", label: "Vehicle types", value: String(typeKeys.length), tone: "plain" },
    ...(latest && fmtDate(latest.updated_at)
      ? [{ id: "garage.number.updated", label: "Last updated", value: fmtDate(latest.updated_at) as string, tone: "plain" as const }]
      : []),
  ];

  /**
   * Vehicle parameters are read by an engineer, so a nested object is rendered as its own labelled
   * values rather than as `{"a":0.826,"b":0.704}`: the stringified form was clipped at 390 and at
   * 1280, which made it unreadable at every width. A value that cannot be rendered as a number or
   * a short string says so instead of dumping the object.
   */
  const formatParamValue = (value: unknown): string => {
    if (value === null || value === undefined) return "not set";
    if (typeof value === "number") return Number.isFinite(value) ? String(value) : "not a number";
    if (typeof value === "boolean") return value ? "yes" : "no";
    if (typeof value === "string") return value;
    if (Array.isArray(value)) {
      return value.every((v) => typeof v === "number")
        ? value.join(", ")
        : `${value.length} values, unformatted`;
    }
    if (typeof value === "object") {
      const entries = Object.entries(value as Record<string, unknown>);
      if (entries.every(([, v]) => typeof v === "number" || typeof v === "string")) {
        return entries.map(([k, v]) => `${k} ${String(v)}`).join(" · ");
      }
      return `${entries.length} values, unformatted`;
    }
    return "unformatted";
  };

  const paramRows = selected
    ? Object.entries(selected.params).map(([k, v]) => ({
        label: paramLabel(k),
        value: formatParamValue(v) + (paramUnit(k) ? ` ${paramUnit(k)}` : ""),
      }))
    : [];

  return (
    <StudioShell
      pageId="garage"
      title="Vehicle Garage"
      subtitle={`${profiles.length} saved configuration${profiles.length !== 1 ? "s" : ""}. Select a card to see every parameter, or load it into the simulator.`}
      status={loading ? { label: "Loading", tone: "idle" } : loadError ? { label: "Not loaded", tone: "idle" } : { label: `${profiles.length} saved`, tone: "ok" }}
      numbers={numbers}
      // The one action this page exists for: start a new setup. It was a link in the secondary
      // row, which left the cockpit without a primary action and the page the only one of the
      // studios that did not match the shell.
      primaryAction={{ label: "New setup", onClick: () => router.push("/quarter-car") }}
      secondaryActions={
        <>
          <button type="button" onClick={fetchProfiles} disabled={loading}
            className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs text-gray-200 hover:text-signal disabled:opacity-50">
            <RefreshCw size={12} className={loading ? "animate-spin" : ""} /> Refresh
          </button>
        </>
      }
      leftCards={
        <StudioCard title="Find a setup" testId="garage-filters">
          <div className="relative">
            <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-zinc-400" />
            <input type="text" aria-label="Search setups" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} placeholder="Search setups"
              className="w-full rounded border border-hairline bg-carbon py-1.5 pl-8 pr-8 text-sm text-white placeholder:text-zinc-500 focus:border-signal/60 focus:outline-none" />
            {searchQuery && (
              <button onClick={() => setSearchQuery("")} aria-label="Clear search" className="absolute right-2 top-1/2 -translate-y-1/2 text-zinc-400 hover:text-zinc-200"><X size={13} /></button>
            )}
          </div>
          {!loading && profiles.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {["ALL", "QUARTER_CAR", "HALF_CAR", "FULL_CAR"].map((type) => {
                const count = typeCounts[type] ?? 0;
                if (type !== "ALL" && count === 0) return null;
                const meta = VEHICLE_META[type];
                return (
                  <button key={type} onClick={() => setFilterType(type)}
                    className={`rounded-full border px-2.5 py-1 text-xs ${filterType === type ? "border-signal bg-signal text-carbon" : "border-hairline bg-carbon text-gray-300 hover:text-white"}`}>
                    {meta?.label ?? "All Types"} <span className="opacity-60">({count})</span>
                  </button>
                );
              })}
            </div>
          )}
        </StudioCard>
      }
      numbersColumn={selected ? { rows: paramRows, title: `Parameters: ${selected.name}` } : undefined}
      footer={{ runAt: loadedAt, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3">
        {toast && (
          <div role="alert" aria-live="polite" className={`flex items-center justify-between gap-3 rounded border px-4 py-2 text-sm ${toast.type === "success" ? "border-signal/50 text-gray-100" : "border-fault/50 text-fault"} bg-panel`}>
            {toast.msg}
            <button onClick={() => setToast(null)} aria-label="Dismiss notification" className="opacity-50 hover:opacity-100"><X size={13} /></button>
          </div>
        )}
        {loadError && (
          <div role="alert" className="flex items-center justify-between gap-3 rounded border border-signal/50 bg-panel px-4 py-3 text-sm text-gray-100">
            <div className="flex items-center gap-2.5"><AlertTriangle size={16} className="shrink-0 text-signal" /><span>{loadError}</span></div>
            <button type="button" onClick={fetchProfiles} className="shrink-0 rounded bg-signal px-3 py-1 text-xs font-bold text-carbon hover:brightness-110">Retry</button>
          </div>
        )}
        <StudioCard title="Saved setups" testId="garage-setups">
          {loading && <div className="grid grid-cols-1 gap-3 md:grid-cols-2">{[1, 2, 3, 4].map((i) => <SkeletonCard key={i} />)}</div>}

          {!loading && !loadError && profiles.length === 0 && (
            <div className="flex h-56 flex-col items-center justify-center rounded border border-dashed border-hairline text-gray-400">
              <Car size={40} className="mb-3 opacity-20" />
              <h2 className="mb-1 text-lg font-medium text-white">Your Garage is Empty</h2>
              <p className="mb-4 max-w-sm text-center text-sm">Save a vehicle configuration from any simulation module to store and reload it here.</p>
              <Link href="/quarter-car" className="flex items-center gap-2 rounded bg-signal px-4 py-2 font-bold text-carbon hover:brightness-110"><Plus size={16} /> Create Your First Setup</Link>
            </div>
          )}

          {!loading && profiles.length > 0 && filtered.length === 0 && (
            <div className="flex h-40 flex-col items-center justify-center text-gray-400">
              <Layers size={36} className="mb-3 opacity-30" />
              <p className="text-sm">No profiles match &quot;<span className="text-gray-300">{searchQuery}</span>&quot;</p>
              <button onClick={() => { setSearchQuery(""); setFilterType("ALL"); }} className="mt-3 text-xs text-signal hover:underline">Clear filters</button>
            </div>
          )}

          {!loading && filtered.length > 0 && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {filtered.map((p) => {
                const meta = VEHICLE_META[p.vehicle_type] ?? { label: p.vehicle_type, color: "text-gray-400", href: "/" };
                const isSel = selected?.id === p.id;
                return (
                  <div key={p.id} data-testid="garage-card" data-selected={isSel ? "true" : "false"}
                    className={`flex flex-col rounded border bg-carbon p-3 ${isSel ? "border-signal/60" : "border-hairline hover:border-white/25"}`}>
                    <div className="mb-2 flex items-start justify-between gap-2">
                      <button type="button" onClick={() => setSelectedId(p.id)} aria-pressed={isSel} className="min-w-0 text-left">
                        <h2 className="truncate text-sm font-bold text-white">{p.name}</h2>
                        <span className={`text-xs font-semibold uppercase tracking-wider ${meta.color}`}>{meta.label}</span>
                      </button>
                      <button onClick={() => deleteProfile(p.id)} disabled={deletingId === p.id} aria-label={`Delete setup ${p.name}`}
                        className="shrink-0 rounded p-1 text-gray-400 hover:text-fault disabled:opacity-30">
                        {deletingId === p.id ? <div className="h-4 w-4 animate-spin rounded-full border border-fault border-t-transparent" /> : <Trash2 size={14} />}
                      </button>
                    </div>
                    <div className="mb-2 grid grid-cols-1 gap-y-1">
                      {Object.entries(p.params).slice(0, 6).map(([k, v]) => (
                        <div key={k} className="flex min-w-0 justify-between gap-1">
                          <span className="text-xs text-zinc-400">{paramLabel(k)}</span>
                          <span className="shrink-0 font-mono text-xs text-gray-200">{typeof v === "object" ? "..." : `${String(v)}${paramUnit(k) ? ` ${paramUnit(k)}` : ""}`}</span>
                        </div>
                      ))}
                    </div>
                    {Object.keys(p.params).length > 6 && (
                      <button type="button" onClick={() => setSelectedId(p.id)} className="mb-2 text-left text-xs text-signal hover:underline">
                        All {Object.keys(p.params).length} parameters in the Numbers column
                      </button>
                    )}
                    <div className="mt-auto flex items-center justify-between">
                      <span className="text-xs text-zinc-400">{fmtDate(p.updated_at) ?? "No saved date"}</span>
                      <Link href={`${meta.href}?load=${p.id}`} className="flex items-center gap-1 text-xs font-bold text-gray-300 hover:text-signal">Load Setup <ArrowRight size={13} /></Link>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </StudioCard>
      </div>
    </StudioShell>
  );
}
