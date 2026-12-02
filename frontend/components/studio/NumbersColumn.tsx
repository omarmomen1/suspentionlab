"use client";

import { ReactNode, useState } from "react";

export interface NumbersRow {
  label: string;
  value: string;
  unit?: string;
}

export interface NumbersColumnProps {
  rows: NumbersRow[];
  title?: string;
  /** Everything else the page can be given: presets, uploads, hardpoints. Revealed, never removed. */
  allInputs?: ReactNode;
  allInputsLabel?: string;
}

/**
 * The right-hand NUMBERS column: the inputs behind the four cockpit numbers, plus the way
 * into everything else. The mock's answer to "where do the rest of the inputs live".
 */
export default function NumbersColumn({ rows, title = "Numbers", allInputs, allInputsLabel = "All inputs" }: NumbersColumnProps) {
  const [open, setOpen] = useState(false);
  return (
    <section data-testid="studio-numbers-column" className="flex h-full flex-col rounded border border-hairline bg-panel">
      <header className="border-b border-hairline px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">{title}</h2>
      </header>
      <dl className="divide-y divide-white/5">
        {rows.map((r) => (
          <div key={r.label} className="flex items-baseline justify-between gap-2 px-3 py-1.5">
            <dt className="text-xs text-gray-400">{r.label}</dt>
            <dd className="font-mono text-xs tabular-nums text-gray-100">
              {r.value}
              {r.unit ? <span className="ml-1 text-gray-500">{r.unit}</span> : null}
            </dd>
          </div>
        ))}
      </dl>
      {allInputs ? (
        <div className="mt-auto border-t border-hairline p-2">
          <button
            type="button"
            data-testid="studio-all-inputs"
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
            className="w-full rounded border border-hairline bg-carbon px-2 py-1.5 text-xs text-gray-300 hover:border-signal hover:text-signal"
          >
            {open ? "Hide inputs" : allInputsLabel}
          </button>
          {open ? <div className="mt-2">{allInputs}</div> : null}
        </div>
      ) : null}
    </section>
  );
}
