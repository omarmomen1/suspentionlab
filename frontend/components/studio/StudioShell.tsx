"use client";

import { ReactNode, useState } from "react";
import { List, Loader2, Redo2, RotateCcw, Save, Undo2 } from "lucide-react";
import EverythingDrawer from "./EverythingDrawer";
import ViewModeToggle from "./ViewModeToggle";
import { StudioItem, ViewMode } from "./viewMode";

export interface CockpitNumber {
  id: string;
  label: string;
  value: string;
  unit?: string;
  hint?: string;
}

export interface CockpitAction {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  loading?: boolean;
}

export interface StudioShellProps {
  pageId: string;
  title: string;
  subtitle?: string;
  status?: { label: string; tone?: "ok" | "warn" | "bad" | "idle" };
  numbers: CockpitNumber[];
  primaryAction?: CockpitAction;
  /** Page controls that must stay in the cockpit, such as export or preset pickers. */
  secondaryActions?: ReactNode;
  onUndo?: () => void;
  onRedo?: () => void;
  onReset?: () => void;
  onSave?: () => void;
  mode: ViewMode;
  onModeChange: (mode: ViewMode) => void;
  pinned: readonly string[];
  onPin: (id: string) => void;
  inventory: StudioItem[];
  children: ReactNode;
}

const TONE: Record<string, string> = {
  ok: "border-[#C8F04B]/40 bg-[#C8F04B]/10 text-[#C8F04B]",
  warn: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  bad: "border-red-500/40 bg-red-500/10 text-red-300",
  idle: "border-white/15 bg-white/5 text-zinc-400",
};

/**
 * Layer 1 of the studio organization: the cockpit. Identity line, one status chip,
 * the headline numbers, the page actions and the two controls that change how much of
 * the page is on screen. Children are passed in and are never unmounted by the toggle.
 */
export default function StudioShell({
  pageId,
  title,
  subtitle,
  status,
  numbers,
  primaryAction,
  secondaryActions,
  onUndo,
  onRedo,
  onReset,
  onSave,
  mode,
  onModeChange,
  pinned,
  onPin,
  inventory,
  children,
}: StudioShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const iconButton =
    "p-1.5 text-zinc-500 hover:text-zinc-100 disabled:opacity-40 disabled:hover:text-zinc-500 transition-colors";

  return (
    <div data-testid="studio-cockpit" data-page={pageId} className="flex flex-col h-full min-h-0 bg-[#07090E] text-white">
      <header className="shrink-0 border-b border-white/10 bg-[#090B10] px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold tracking-wide text-white">{title}</h1>
            {subtitle ? <p className="truncate text-xs text-zinc-500">{subtitle}</p> : null}
          </div>

          {status ? (
            <span
              data-testid="studio-status"
              className={`rounded border px-2 py-0.5 text-xs font-mono uppercase tracking-wide ${TONE[status.tone ?? "idle"]}`}
            >
              {status.label}
            </span>
          ) : null}

          <div className="ml-auto flex items-center gap-1">
            <button type="button" aria-label="Undo" className={iconButton} onClick={onUndo} disabled={!onUndo}>
              <Undo2 size={14} />
            </button>
            <button type="button" aria-label="Redo" className={iconButton} onClick={onRedo} disabled={!onRedo}>
              <Redo2 size={14} />
            </button>
            <button type="button" aria-label="Reset" className={iconButton} onClick={onReset} disabled={!onReset}>
              <RotateCcw size={14} />
            </button>
            <button type="button" aria-label="Save" className={iconButton} onClick={onSave} disabled={!onSave}>
              <Save size={14} />
            </button>
          </div>

          <ViewModeToggle mode={mode} onChange={onModeChange} />

          <button
            type="button"
            data-testid="open-everything-drawer"
            onClick={() => setDrawerOpen(true)}
            className="inline-flex items-center gap-1.5 border border-white/10 bg-[#13181D] px-2.5 py-1 text-xs text-zinc-300 hover:text-zinc-50"
          >
            <List size={12} />
            Everything on this page
          </button>

          {primaryAction ? (
            <button
              type="button"
              data-testid="studio-primary-action"
              onClick={primaryAction.onClick}
              disabled={primaryAction.disabled || primaryAction.loading}
              className="inline-flex items-center gap-1.5 bg-[#C8F04B] px-3 py-1 text-xs font-bold text-[#0C0F12] hover:bg-[#d6f56e] disabled:opacity-50"
            >
              {primaryAction.loading ? <Loader2 size={12} className="animate-spin" /> : null}
              {primaryAction.label}
            </button>
          ) : null}
        </div>

        {secondaryActions ? (
          <div
            data-testid="studio-secondary-actions"
            className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-white/5 pt-2"
          >
            {secondaryActions}
          </div>
        ) : null}

        {numbers.length > 0 ? (
          <dl data-testid="studio-numbers" className="mt-2 flex flex-wrap items-baseline gap-x-6 gap-y-1">
            {numbers.map((n) => (
              <div key={n.id} className="flex items-baseline gap-1.5" title={n.hint}>
                <dt className="text-xs uppercase tracking-wide text-zinc-500">{n.label}</dt>
                <dd className="font-mono text-sm text-zinc-100">
                  {n.value}
                  {n.unit ? <span className="ml-0.5 text-xs text-zinc-500">{n.unit}</span> : null}
                </dd>
              </div>
            ))}
          </dl>
        ) : null}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>

      <EverythingDrawer
        open={drawerOpen}
        items={inventory}
        pinned={pinned}
        onClose={() => setDrawerOpen(false)}
        onPin={onPin}
      />
    </div>
  );
}
