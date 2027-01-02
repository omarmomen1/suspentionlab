"use client";

import { ReactNode, useState } from "react";
import { List, Loader2, Redo2, RotateCcw, Save, Undo2 } from "lucide-react";
import CockpitCard from "./CockpitCard";
import EverythingDrawer from "./EverythingDrawer";
import NumbersColumn, { NumbersColumnProps } from "./NumbersColumn";
import StudioFooter, { StudioFooterProps } from "./StudioFooter";
import ViewModeToggle from "./ViewModeToggle";
import { SOLVER_FRAME_NOTE } from "../../lib/frameConvention";
import { driveLayoutLine } from "../../lib/driveLayout";
import { CockpitNumber, StudioItem, ViewMode } from "./viewMode";

export type { CockpitNumber } from "./viewMode";

export interface CockpitAction {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  loading?: boolean;
  /** Why the action is unavailable, for a disabled state the label alone cannot explain. */
  title?: string;
}

export interface StudioShellProps {
  pageId: string;
  title: string;
  subtitle?: string;
  /** The method or build badge that sits beside the title, such as "Pacejka MF 5.2". */
  methodLabel?: string;
  status?: { label: string; tone?: "ok" | "warn" | "bad" | "idle"; title?: string };
  /** The four numbers that matter. They render as the 2x2 cockpit card in the left column. */
  numbers: CockpitNumber[];
  /** What to say when there are no numbers: the reason, not always "run the solver". */
  cockpitEmpty?: string;
  /** A line that must sit above the numbers themselves, such as where they came from. */
  aboveNumbers?: ReactNode;
  primaryAction?: CockpitAction;
  /** Page controls that must stay in the cockpit, such as export or preset pickers. */
  secondaryActions?: ReactNode;
  /** Cards stacked under the cockpit: the verdict, the test conditions. */
  leftCards?: ReactNode;
  /** The right-hand NUMBERS column and the way into everything else. */
  numbersColumn?: NumbersColumnProps;
  footer?: StudioFooterProps;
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
  warn: "border-signal/60 bg-carbon text-signal",
  bad: "border-red-500/40 bg-red-500/10 text-red-300",
  idle: "border-white/15 bg-white/5 text-zinc-400",
};

/**
 * The studio page frame: identity line and actions, the mode row, then the mock's three
 * columns, then the receipt strip. Left is the cockpit card and the page's verdict cards,
 * centre is the panel, right is the numbers behind the cockpit. Everything the page can do
 * stays reachable: nothing is moved into the drawer, the drawer only indexes it.
 */
export default function StudioShell({
  pageId,
  title,
  subtitle,
  methodLabel,
  status,
  numbers,
  aboveNumbers,
  cockpitEmpty,
  primaryAction,
  secondaryActions,
  leftCards,
  numbersColumn,
  footer,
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
  const driveNote = driveLayoutLine(pageId);
  const iconButton =
    "p-1.5 text-zinc-500 hover:text-zinc-100 disabled:opacity-40 disabled:hover:text-zinc-500 transition-colors";

  return (
    <div data-testid="studio-cockpit" data-page={pageId} className="flex min-h-full flex-col bg-black text-white lg:h-full lg:min-h-0">
      <header className="shrink-0 border-b border-white/10 bg-[#090B10] px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <div className="min-w-0">
            {/* The title keeps one line from lg up, so a long one cannot push the strip open.
                The subtitle wraps at every width: it is per-page prose whose length varies from
                a few words to a paragraph, its tail is where the qualifier lives ("not comparable
                with...", "not validation against a measured vehicle"), and at 1280 that tail was
                being cut on the surface a customer on a laptop actually sees. Wrapping costs
                header height and nothing else; the frame note below it already wraps. */}
            <h1 className="text-sm font-semibold tracking-wide text-white lg:truncate">{title}</h1>
            {subtitle ? <p className="text-xs text-zinc-500">{subtitle}</p> : null}
            <p
              data-testid="frame-note"
              className="mt-0.5 text-xs leading-snug text-zinc-400"
              title="Coordinate frame and sign convention of every solver number on this page"
            >
              {SOLVER_FRAME_NOTE}
            </p>
            {/* Which axle drives, said on the page rather than left to a number that comes back
                unchanged. A page that reads a layout says what it changes and what it must not
                change; a page that does not says so. Rendered from one map so no page can stay
                silent: see lib/driveLayout.ts. */}
            {driveNote ? (
              <p
                data-testid="drive-layout-note"
                className="mt-0.5 text-xs leading-snug text-zinc-400"
                title="Whether this page's numbers depend on which axle drives the car"
              >
                {driveNote}
              </p>
            ) : null}
          </div>

          {methodLabel ? (
            <span className="rounded border border-white/10 px-2 py-0.5 text-xs text-zinc-400">{methodLabel}</span>
          ) : null}

          {status ? (
            <span
              data-testid="studio-status"
              title={status.title}
              className={`rounded border px-2 py-0.5 font-mono text-xs uppercase tracking-wide ${TONE[status.tone ?? "idle"]}`}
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

          {primaryAction ? (
            <button
              type="button"
              data-testid="studio-primary-action"
              onClick={primaryAction.onClick}
              disabled={primaryAction.disabled || primaryAction.loading}
              title={primaryAction.title}
              aria-busy={primaryAction.loading ? true : undefined}
              className="inline-flex items-center gap-1.5 bg-[#C8F04B] px-3 py-1.5 text-xs font-bold text-[#0C0F12] hover:bg-[#d6f56e] disabled:opacity-50"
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
      </header>

      <div className="flex shrink-0 flex-wrap items-center gap-3 border-b border-white/10 bg-[#090B10] px-4 py-1.5">
        <ViewModeToggle mode={mode} onChange={onModeChange} />
        <span data-testid="studio-pinned-count" className="text-xs text-zinc-500">
          {pinned.length} {pinned.length === 1 ? "panel pinned" : "panels pinned"}
        </span>
        <button
          type="button"
          data-testid="open-everything-drawer"
          onClick={() => setDrawerOpen(true)}
          className="ml-auto inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#13181D] px-2.5 py-1 text-xs text-zinc-300 hover:text-zinc-50"
        >
          <List size={12} />
          Everything on this page
        </button>
      </div>

      <div className="flex-1 px-4 py-3 lg:min-h-0 lg:overflow-y-auto">
        {/* Narrow screens read in the order a person needs the answer: cockpit, verdict,
            conditions, numbers, then the panel. The numbers come before the charts, not after
            them, so nobody has to scroll past every plot to reach the result. */}
        <div className="flex flex-col gap-3 lg:flex-row lg:items-stretch">
          <aside
            data-testid="studio-left-column"
            className="order-1 flex w-full flex-col gap-3 lg:w-[300px] lg:shrink-0"
          >
            {aboveNumbers}
            <CockpitCard numbers={numbers} emptyMessage={cockpitEmpty} />
            {leftCards}
          </aside>

          <div data-testid="studio-centre-column" className="order-3 min-w-0 flex-1 lg:order-2">
            {children}
          </div>

          {numbersColumn ? (
            <aside
              data-testid="studio-right-column"
              className="order-2 w-full lg:order-3 lg:w-[280px] lg:shrink-0 lg:self-stretch"
            >
              <NumbersColumn {...numbersColumn} />
            </aside>
          ) : null}
        </div>
      </div>

      <StudioFooter {...footer} />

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
