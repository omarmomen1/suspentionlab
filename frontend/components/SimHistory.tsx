"use client";
import React, { useState, useEffect, useRef } from "react";
import { History, ChevronRight, Clock, X } from "lucide-react";
import { historyZetaLabel } from "../lib/v2/historyZeta";


interface HistoryEntry {
  id: string;
  timestamp: number;
  label: string;
  params: Record<string, any>;
  metrics: {
    rms_body_accel: number;
    peak_transmissibility: number;
    peak_susp_travel: number;
    f_n_s: number;
    /** Null when the solver reported no ratio (overdamped); absent when the run has no such field. */
    zeta_s?: number | null;
  };
}

const MAX_ENTRIES = 20;

export function saveSimulationToHistory(
  storageKey: string,
  params: Record<string, any>,
  results: Record<string, unknown>,
  label?: string,
) {
  const entry: HistoryEntry = {
    id:        `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    timestamp: Date.now(),
    label:     label || new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }),
    params,
    metrics: {
      rms_body_accel:       (results.rms_body_accel as number) ?? 0,
      peak_transmissibility:(results.peak_transmissibility as number) ?? 0,
      peak_susp_travel:     (results.peak_susp_travel as number) ?? 0,
      f_n_s:                (results.f_n_s as number) ?? 0,
      zeta_s:               typeof results.zeta_s === "number" ? results.zeta_s : results.zeta_s === null ? null : undefined,
    },
  };
  try {
    const raw      = localStorage.getItem(storageKey);
    const existing = raw ? (JSON.parse(raw) as HistoryEntry[]) : [];
    const updated  = [entry, ...existing].slice(0, MAX_ENTRIES);
    localStorage.setItem(storageKey, JSON.stringify(updated));
  } catch {
    // localStorage unavailable (SSR or private mode)
  }
  return entry;
}

interface SimHistoryProps {
  storageKey: string;
  onRestore: (params: Record<string, any>) => void;
  renderParams?: (params: Record<string, any>, metrics: any) => [string, number | string | undefined][];
}

export default function SimHistory({ storageKey, onRestore, renderParams }: SimHistoryProps) {
  const [open,    setOpen]    = useState(false);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const triggerRef = useRef<HTMLButtonElement>(null);


  // Escape key handler
  useEffect(() => {
    if (!open) return;
    const triggerEl = triggerRef.current;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      triggerEl?.focus();
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setTimeout(() => {
      try {
        const raw = localStorage.getItem(storageKey);
        if (!raw) { setHistory([]); return; }
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          const validated = parsed.filter(item => item && typeof item === "object" && item.id && item.params && item.metrics);
          setHistory(validated);
        } else {
          setHistory([]);
        }
      } catch {
        setHistory([]);
      }
    }, 0);
  }, [open, storageKey]);

  const clearHistory = () => {
    localStorage.removeItem(storageKey);
    setHistory([]);
  };

  const removeEntry = (id: string) => {
    const updated = history.filter((h) => h.id !== id);
    localStorage.setItem(storageKey, JSON.stringify(updated));
    setHistory(updated);
  };

  return (
    <div className="relative">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="flex items-center gap-1.5 px-3 py-1.5 bg-[#141416] border border-[#252525]
          hover:bg-[#1e1e20] rounded-lg text-xs font-medium transition-colors"
      >
        <History size={13} aria-hidden="true" /> History
        {history.length > 0 && (
          <span className="ml-0.5 text-xs font-bold bg-signal/20 text-signal
            rounded-full px-1.5 min-w-[18px] text-center">
            {history.length}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Simulation History"
          className="absolute top-full mt-2 right-0 z-50 w-[340px] bg-[#0d0d0f] border border-[#252525]
          rounded-xl shadow-2xl overflow-hidden"
        >
          <div className="flex items-center justify-between px-4 py-2.5 border-b border-[#1e1e1e]">
            <h3 className="text-xs font-bold text-white">Simulation History</h3>
            <div className="flex items-center gap-3">
              {history.length > 0 && (
                <button
                  type="button"
                  onClick={clearHistory}
                  className="text-xs text-gray-400 hover:text-red-400 transition-colors"
                >
                  Clear all
                </button>
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close history"
                className="text-gray-400 hover:text-white transition-colors p-1"
              >
                <X size={13} />
              </button>
            </div>
          </div>

          <div className="max-h-[400px] overflow-y-auto custom-scrollbar">
            {history.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-10 gap-2">
                <Clock size={28} className="text-zinc-300" />
                <p className="text-xs text-zinc-300">No simulations yet. Run the solver to start building history.</p>
              </div>
            ) : (
              history.map((entry) => (
                <div key={entry.id}
                  className="px-4 py-3 border-b border-[#1a1a1a] flex items-start justify-between gap-2 hover:bg-[#111113]">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 mb-1">
                      <Clock size={10} className="text-zinc-300 shrink-0" />
                      <span className="text-xs text-zinc-400">
                        {new Date(entry.timestamp).toLocaleString("en-GB", {
                          day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
                        })}
                      </span>
                    </div>
                    <div className="grid grid-cols-3 gap-x-3 gap-y-0.5">
                      {(renderParams ? renderParams(entry.params, entry.metrics) : [
                        ["ks", entry.params.k_s],
                        ["c",  entry.params.c],
                        ["RMS", entry.metrics.rms_body_accel],
                        ["TX",  entry.metrics.peak_transmissibility],
                        ["ζ",   historyZetaLabel(entry.metrics.zeta_s)],
                        ["fₙ",  entry.metrics.f_n_s],
                      ]).map(([label, val]) => (
                        <div key={String(label)} className="flex items-center gap-1">
                          <span className="text-xs text-zinc-300">{label}:</span>
                          <span className="text-xs font-mono text-gray-400">
                            {typeof val === "number" ? val.toFixed(2) : (val ?? "N/A")}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    <button onClick={() => { onRestore(entry.params); setOpen(false); }}
                      className="flex items-center gap-0.5 text-xs text-signal hover:text-white
                        font-bold transition-colors">
                      Load <ChevronRight size={11} />
                    </button>
                    <button onClick={() => removeEntry(entry.id)}
                      className="text-xs text-zinc-300 hover:text-red-400 transition-colors">
                      Remove
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
