"use client";

import { ReactNode } from "react";

export const fieldClass =
  "w-full rounded border border-hairline bg-carbon px-2 py-1.5 font-mono text-xs text-gray-100 focus:border-signal focus:outline-none";

export function FormField({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <label className={`block space-y-1 ${className}`}>
      <span className="text-xs font-semibold uppercase tracking-wide text-gray-400">{label}</span>
      {children}
    </label>
  );
}

export function SecondaryButton({ children, onClick, type = "button", disabled }: { children: ReactNode; onClick?: () => void; type?: "button" | "submit"; disabled?: boolean }) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className="rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-gray-200 hover:border-signal hover:text-signal disabled:opacity-40"
    >
      {children}
    </button>
  );
}

/** A plain data table in the studio style. Scrolls inside its own box on a phone. */
export function DataTable({ head, rows, testId }: { head: string[]; rows: ReactNode[][]; testId?: string }) {
  return (
    <div className="overflow-x-auto" data-testid={testId}>
      <table className="w-full font-mono text-xs">
        <thead>
          <tr className="border-b border-hairline text-left text-gray-400">
            {head.map((h) => (
              <th key={h} className="whitespace-nowrap px-2 py-1.5 font-semibold">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-white/5 text-gray-100">
              {r.map((c, j) => (
                <td key={j} className="whitespace-nowrap px-2 py-1.5 tabular-nums">{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
