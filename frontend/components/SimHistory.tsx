"use client";
import React, { useState, useEffect, useRef } from "react";
import { History, ChevronRight, Clock, X } from "lucide-react";
import { historyZetaLabel } from "../lib/v2/historyZeta";
import { useAuth } from "../contexts/AuthContext";


/**
 * Where the run list lives, said in the panel rather than assumed by the reader.
 *
 * The list is localStorage: it is this browser's, not the account's. The runs themselves are on the
 * server - every solve writes a jobs row with its inputs and result - but nothing on this panel can
 * fetch them back, so a reader who takes "History" to mean account history will look for these runs
 * on another machine and conclude the work is gone. It is not gone; it is unreachable from there.
 */
export const HISTORY_IS_BROWSER_LOCAL =
  "History stays in this browser. It is not part of your account, and anyone else who signs in on this browser can see it.";

/** Who wrote the entries in this browser, so the panel can say whose they are. */
export const historyOwnerKey = (storageKey: string) => `${storageKey}__owner`;

/**
 * The account this tab is signed in as, for saveSimulationToHistory.
 *
 * The saves happen in page handlers that have no auth hook of their own, and threading a user id
 * through four call sites would put the ownership fact in four places. The mounted panel records it
 * once, and a save that happens before any panel has mounted records no owner - which is the honest
 * state and what the "these runs do not record which account saved them" line is for.
 */
let currentOwner: string | null = null;
export function setHistoryOwner(id: string | null) {
  currentOwner = id && id.trim() ? id.trim() : null;
}

/** What the panel says when the entries were written by a different account. */
export const historyOtherOwnerNote = (who: string) =>
  `These runs were saved on this browser by ${who}, not by the account signed in now.`;

/** What the panel says when nothing recorded who wrote them. */
export const HISTORY_UNOWNED_NOTE =
  "These runs do not record which account saved them, so they may not be yours.";

/** What the clear control says it destroys. */
export const CLEAR_SCOPE = "Clear all (this browser)";

export interface HistoryEntry {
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
  owner?: string | null,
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
    // One key, one fact: which account wrote these entries. Everything the panel says about whose
    // history this is follows from it.
    const writer = owner ?? currentOwner;
    if (writer) localStorage.setItem(historyOwnerKey(storageKey), writer);
    const raw      = localStorage.getItem(storageKey);
    const existing = raw ? (JSON.parse(raw) as HistoryEntry[]) : [];
    const updated  = [entry, ...existing].slice(0, MAX_ENTRIES);
    localStorage.setItem(storageKey, JSON.stringify(updated));
  } catch {
    // localStorage unavailable (SSR or private mode)
  }
  return entry;
}

export interface SimHistoryProps {
  storageKey: string;
  onRestore: (params: Record<string, any>) => void;
  renderParams?: (params: Record<string, any>, metrics: any) => [string, number | string | undefined][];
}

/**
 * One saved run, laid out so no two pieces of text can land on each other.
 *
 * The row used to put the values in a three-column grid beside a column of buttons, in a 340 px
 * panel. A value longer than its cell - a roll distribution printed raw, "54.5984622742155%" -
 * did not wrap or clip, it painted straight through the two values to its right and under the
 * Remove button: 80 leaf overlaps across 20 rows at 1440. The layout was one band shared by
 * values and buttons.
 *
 * Now the buttons sit on the timestamp line, which holds nothing else long, and the values get a
 * band of their own below them. Every value cell can shrink (`min-w-0`) and clips to its own box
 * (`truncate`) with the full text in `title`, so a long value costs its neighbours nothing.
 */
export function HistoryRow({
  entry,
  renderParams,
  onRestore,
  onRemove,
}: {
  entry: HistoryEntry;
  renderParams?: SimHistoryProps["renderParams"];
  onRestore: (params: Record<string, any>) => void;
  onRemove: (id: string) => void;
}) {
  const pairs: [string, number | string | undefined][] = renderParams
    ? renderParams(entry.params, entry.metrics)
    : [
        ["ks", entry.params.k_s],
        ["c", entry.params.c],
        ["RMS", entry.metrics.rms_body_accel],
        ["TX", entry.metrics.peak_transmissibility],
        ["ζ", historyZetaLabel(entry.metrics.zeta_s)],
        ["fₙ", entry.metrics.f_n_s],
      ];

  return (
    <div data-testid="sim-history-row" className="px-4 py-3 border-b border-[#1a1a1a] hover:bg-[#111113]">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <Clock size={10} className="text-zinc-300 shrink-0" />
          <span className="truncate text-xs text-zinc-400">
            {new Date(entry.timestamp).toLocaleString("en-GB", {
              day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
            })}
          </span>
        </div>
        <div data-testid="sim-history-row-actions" className="flex shrink-0 items-center gap-2">
          <button onClick={() => onRestore(entry.params)}
            className="flex items-center gap-0.5 text-xs text-signal hover:text-white
              font-bold transition-colors">
            Load <ChevronRight size={11} />
          </button>
          <button onClick={() => onRemove(entry.id)}
            className="text-xs text-zinc-300 hover:text-red-400 transition-colors">
            Remove
          </button>
        </div>
      </div>
      <dl data-testid="sim-history-row-params" className="mt-1 grid grid-cols-2 gap-x-3 gap-y-0.5">
        {pairs.map(([label, val]) => {
          const shown = typeof val === "number" ? val.toFixed(2) : (val ?? "N/A");
          return (
            <div key={String(label)} className="flex min-w-0 items-baseline gap-1">
              <dt className="shrink-0 text-xs text-zinc-300">{label}:</dt>
              <dd className="min-w-0 truncate text-xs font-mono text-gray-400" title={String(shown)}>
                {shown}
              </dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}

export default function SimHistory({ storageKey, onRestore, renderParams }: SimHistoryProps) {
  const [open,    setOpen]    = useState(false);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  // Which account wrote the entries in this browser, read from the same place they are stored.
  const [owner, setOwner] = useState<string | null>(null);
  const { user } = useAuth();
  // Record who is signed in, so a save can say which account wrote it.
  useEffect(() => {
    setHistoryOwner(user ? (user.user_id || user.email) : null);
  }, [user]);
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
        setOwner(localStorage.getItem(historyOwnerKey(storageKey)));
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

  // The owner string as recorded. It is an email when the app knew one, and the id otherwise; the
  // panel only has to say "not you", so either is enough to name.
  const ownerRecorded = owner && owner.trim() ? owner.trim() : null;
  const ownerIsCurrent = Boolean(
    ownerRecorded && user && (ownerRecorded === user.user_id || ownerRecorded === user.email),
  );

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
          className="absolute top-full mt-2 left-0 z-50 w-[340px] max-w-[calc(100vw-2rem)] bg-[#0d0d0f]
          border border-[#252525] rounded-xl shadow-2xl overflow-hidden"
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
                  {CLEAR_SCOPE}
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

          {/* The panel is the surface that lies by omission: a heading that says History reads as
              account history to anyone who has used a real tool. One line says whose list this is,
              and when the entries were written by someone else it says whose they are. */}
          <div className="border-b border-[#1e1e1e] bg-[#111113] px-4 py-2 space-y-1">
            <p
              data-testid="sim-history-browser-local"
              className="text-xs leading-snug text-zinc-400"
            >
              {HISTORY_IS_BROWSER_LOCAL}
            </p>
            {history.length > 0 && ownerRecorded && !ownerIsCurrent && (
              <p
                data-testid="sim-history-other-owner"
                className="text-xs leading-snug text-amber-300"
              >
                {historyOtherOwnerNote(ownerRecorded)}
              </p>
            )}
            {history.length > 0 && !ownerRecorded && (
              <p
                data-testid="sim-history-unowned"
                className="text-xs leading-snug text-amber-300"
              >
                {HISTORY_UNOWNED_NOTE}
              </p>
            )}
          </div>

          <div className="max-h-[400px] overflow-y-auto custom-scrollbar">
            {history.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-10 gap-2">
                <Clock size={28} className="text-zinc-300" />
                <p className="text-xs text-zinc-300">No simulations yet. Run the solver to start building history.</p>
              </div>
            ) : (
              history.map((entry) => (
                <HistoryRow
                  key={entry.id}
                  entry={entry}
                  renderParams={renderParams}
                  onRestore={(params) => { onRestore(params); setOpen(false); }}
                  onRemove={removeEntry}
                />
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
