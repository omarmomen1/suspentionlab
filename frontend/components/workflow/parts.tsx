"use client";

/**
 * Small presentational pieces shared by the workflow pages (investigate, optimize, experiment,
 * compare, cae). They are built on the same tokens as the shared studio components (panel fill,
 * 1px hairline, single lime accent) and add nothing the shared components already provide.
 * Flat only: no gradients, no glow, no orange.
 */

import Link from "next/link";
import { ReactNode } from "react";

export const BTN =
  "inline-flex items-center justify-center gap-1.5 rounded border border-hairline bg-carbon px-2.5 py-1 text-xs text-gray-200 hover:border-signal hover:text-signal disabled:opacity-40 disabled:hover:border-hairline disabled:hover:text-gray-200";
export const BTN_PRIMARY =
  "inline-flex items-center justify-center gap-1.5 rounded bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:brightness-110 disabled:opacity-50";
export const INPUT =
  "w-full rounded border border-hairline bg-carbon px-2 py-1 font-mono text-xs text-gray-100 focus:border-signal focus:outline-none";

export function LinkButton({ href, children, testId }: { href: string; children: ReactNode; testId?: string }) {
  return (
    <Link href={href} data-testid={testId} className={BTN}>
      {children}
    </Link>
  );
}

/** The mock's panel: label row (with the pinned tag), the body, and the chips row inside the card. */
export function PanelFrame({
  title,
  pinned,
  aside,
  children,
  testId,
}: {
  title: string;
  pinned?: boolean;
  aside?: ReactNode;
  children: ReactNode;
  testId?: string;
}) {
  return (
    <section data-testid={testId} className="rounded border border-hairline bg-carbon/40">
      <header className="flex flex-wrap items-center justify-between gap-2 px-3 pt-3">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">{title}</h2>
        <span className="flex items-center gap-2">
          {aside}
          {pinned ? (
            <span className="rounded-full border border-signal/60 px-2 py-0.5 text-xs text-signal">pinned</span>
          ) : null}
        </span>
      </header>
      <div className="p-3">{children}</div>
    </section>
  );
}

/** A notice. The note tone is dark card + lime border + light text (his approved warning treatment). */
export function Callout({
  tone = "note",
  title,
  children,
  testId,
  role,
}: {
  tone?: "note" | "bad";
  title?: string;
  children?: ReactNode;
  testId?: string;
  role?: string;
}) {
  const border = tone === "bad" ? "border-fault/60" : "border-signal/50";
  return (
    <div data-testid={testId} role={role} className={`rounded border ${border} bg-panel px-3 py-2 text-xs text-gray-200`}>
      {title ? <div className={`mb-0.5 font-semibold ${tone === "bad" ? "text-fault" : "text-signal"}`}>{title}</div> : null}
      {children}
    </div>
  );
}

export function KV({ rows }: { rows: Array<{ label: string; value: ReactNode; mono?: boolean }> }) {
  return (
    <dl className="space-y-1 text-xs">
      {rows.map((r) => (
        <div key={r.label} className="flex items-baseline justify-between gap-2">
          <dt className="shrink-0 text-gray-400">{r.label}</dt>
          <dd className={`min-w-0 truncate text-right text-gray-100 ${r.mono === false ? "" : "font-mono"}`}>{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Tag({ children, tone = "plain" }: { children: ReactNode; tone?: "plain" | "lime" | "bad" }) {
  const cls =
    tone === "lime"
      ? "border-signal/60 text-signal"
      : tone === "bad"
        ? "border-fault/60 text-fault"
        : "border-hairline text-gray-300";
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs ${cls}`}>{children}</span>;
}

/** A small titled group inside a panel body. */
export function Group({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className="rounded border border-hairline bg-panel">
      <div className="flex items-center justify-between gap-2 border-b border-hairline px-3 py-1.5">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-400">{title}</h3>
        {aside}
      </div>
      <div className="p-3">{children}</div>
    </div>
  );
}

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  render: (row: T) => ReactNode;
}

/** The table the studio pages use. Scrolls inside its own box, never the page. */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  selectedKey,
  testId,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  selectedKey?: string | null;
  testId?: string;
}) {
  return (
    <div data-testid={testId} className="max-w-full overflow-x-auto rounded border border-hairline">
      <table className="w-full min-w-max text-left text-xs">
        <thead className="border-b border-hairline bg-panel text-gray-400">
          <tr>
            {columns.map((c) => (
              <th key={c.key} className={`px-3 py-2 font-semibold uppercase tracking-wide ${c.align === "right" ? "text-right" : ""}`}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-white/5">
          {rows.map((row) => {
            const key = rowKey(row);
            return (
              <tr
                key={key}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={`${onRowClick ? "cursor-pointer hover:bg-white/[0.03]" : ""} ${selectedKey === key ? "bg-signal/10" : ""}`}
              >
                {columns.map((c) => (
                  <td key={c.key} className={`px-3 py-2 font-mono text-gray-200 ${c.align === "right" ? "text-right" : ""}`}>
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** A labelled slider plus number box: the one control every parameter on these pages uses. */
export function ParamSlider({
  label,
  unit,
  value,
  baseline,
  min,
  max,
  step = 1,
  onChange,
  testId,
}: {
  label: string;
  unit: string;
  value: number;
  baseline?: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
  testId?: string;
}) {
  const delta = baseline !== undefined && baseline !== 0 ? ((value - baseline) / baseline) * 100 : null;
  const outside = value < min || value > max;
  return (
    <div data-testid={testId} className={`rounded border ${outside ? "border-fault/60" : "border-hairline"} bg-panel p-2.5`}>
      <div className="mb-1.5 flex items-baseline justify-between gap-2 text-xs">
        <span className="text-gray-300">{label}</span>
        {delta !== null ? (
          <span className="font-mono text-gray-500">
            {delta >= 0 ? "+" : ""}
            {delta.toFixed(1)}% vs baseline
          </span>
        ) : null}
      </div>
      <div className="flex items-center gap-2">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={Math.min(max, Math.max(min, value))}
          onChange={(e) => onChange(Number(e.target.value))}
          aria-label={label}
          className="min-w-0 flex-1 accent-[#C8F04B]"
        />
        <input
          type="number"
          value={value}
          step={step}
          onChange={(e) => onChange(Number(e.target.value))}
          aria-label={`${label} value`}
          className="w-20 rounded border border-hairline bg-carbon px-1.5 py-0.5 text-right font-mono text-xs text-gray-100 focus:border-signal focus:outline-none"
        />
        <span className="w-9 shrink-0 text-xs text-gray-500">{unit}</span>
      </div>
      {outside ? <p className="mt-1 text-xs text-fault">Outside the supported range {min} to {max} {unit}.</p> : null}
    </div>
  );
}
