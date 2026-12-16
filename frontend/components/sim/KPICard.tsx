"use client";

/**
 * components/sim/KPICard.tsx — shared KPI tile (P1-ARCH-02).
 * Canonical version extracted from the sim pages; supports both the
 * status-coloured variant and a direct accent `color` (kinematics style).
 */

import React from "react";

export type Status = "good" | "warn" | "bad" | "neutral";

interface KPICardProps {
  label: string;
  value: number | string;
  unit?: string;
  sub?: string;
  status?: Status;
  /** Optional explicit accent colour (overrides status colouring). */
  color?: string;
  /** Optional tooltip: what the number is measured at, in the words the page would otherwise leave out. */
  title?: string;
}

const COLOURS: Record<Status, string> = {
  good: "text-signal",
  warn: "text-signal",
  bad: "text-red-400",
  neutral: "text-white",
};

const BORDERS: Record<Status, string> = {
  good: "border-signal/40 bg-black/30",
  warn: "border-signal/40 bg-black/30",
  bad: "border-red-900/40 bg-red-950/10",
  neutral: "border-[#252525]",
};

export function formatKpiValue(val: number | string): string {
  if (typeof val !== "number") return String(val ?? "–");
  if (!Number.isFinite(val)) return "–";
  if (Number.isInteger(val)) return val.toLocaleString();
  const abs = Math.abs(val);
  if (abs >= 1000) return Math.round(val).toLocaleString();
  if (abs >= 100) return val.toFixed(1);
  if (abs >= 10) return val.toFixed(2);
  if (abs >= 1) return val.toFixed(2);
  return val.toFixed(3);
}

export default function KPICard({
  label, value, unit, sub, status = "neutral", color, title,
}: KPICardProps) {
  const valueClass = color ? "" : COLOURS[status];
  const borderClass = color ? "border-[#252525]" : BORDERS[status];
  const displayValue = formatKpiValue(value);

  return (
    <div
      className={`bg-[#141416] border ${borderClass} rounded-xl p-3 flex flex-col gap-0.5 min-w-0 overflow-hidden`}
      aria-label={`${label}: ${displayValue} ${unit || ''}${status !== 'neutral' ? `, status: ${status}` : ''}`}
      title={title}
    >
      <span className="text-xs font-bold tracking-[0.16em] text-gray-400 uppercase leading-tight break-words">{label}</span>
      <span
        className={`text-[1.1rem] font-bold font-mono leading-tight truncate overflow-hidden whitespace-nowrap ${valueClass}`}
        style={color ? { color } : undefined}
      >
        {displayValue}
        {unit && <span className="text-[0.65rem] text-gray-400 ml-1 font-sans">{unit}</span>}
        {status !== "neutral" && <span className="sr-only"> ({status})</span>}
      </span>
      {sub && <span className="text-xs text-gray-400 leading-tight break-words">{sub}</span>}
    </div>
  );
}
