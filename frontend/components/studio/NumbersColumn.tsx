"use client";

import { ReactNode, useState } from "react";

export interface NumbersRow {
  label: string;
  value: string;
  unit?: string;
  /** Where the number came from, when the label alone does not say. Shown under the value. */
  note?: string;
}

export interface NumbersColumnProps {
  rows: NumbersRow[];
  title?: string;
  /**
   * One line saying what the rows below are worth, for a page whose run did not finish cleanly.
   * Rendered inside the card, above the rows, so the caveat travels with the numbers rather than
   * living in a banner the reader may have scrolled past.
   */
  note?: ReactNode;
  /** Everything else the page can be given: presets, uploads, hardpoints. Revealed, never removed. */
  allInputs?: ReactNode;
  allInputsLabel?: string;
  /** One line saying what the inputs card holds, so the card is never an empty box. */
  allInputsHint?: string;
}

/**
 * The right-hand column: the inputs behind the four cockpit numbers, then the way into
 * everything else.
 *
 * The numbers card is exactly as tall as its rows. The inputs card takes whatever height is
 * left, so a page with six setup values and a page with twenty both end up with a full column
 * and nobody has to invent values to fill it.
 */
export default function NumbersColumn({
  rows,
  title = "Numbers",
  note,
  allInputs,
  allInputsLabel = "All inputs",
  allInputsHint = "Presets, tire file, hardpoints and overrides for this run.",
}: NumbersColumnProps) {
  const [open, setOpen] = useState(false);
  return (
    <div data-testid="studio-numbers-column" className="flex h-full min-h-0 flex-col gap-3">
      <section data-testid="studio-numbers-card" className="shrink-0 rounded border border-hairline bg-panel">
        <header className="border-b border-hairline px-3 py-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">{title}</h2>
        </header>
        {note ? (
          <p
            data-testid="studio-numbers-note"
            className="border-b border-hairline bg-carbon px-3 py-2 font-mono text-xs leading-relaxed text-zinc-300"
          >
            {note}
          </p>
        ) : null}
        <dl className="divide-y divide-white/5">
          {rows.map((r) => (
            <div key={r.label} className="px-3 py-1.5">
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-xs text-gray-400">{r.label}</dt>
                <dd className="font-mono text-xs tabular-nums text-gray-100">
                  {r.value}
                  {r.unit ? <span className="ml-1 text-gray-500">{r.unit}</span> : null}
                </dd>
              </div>
              {r.note ? <p className="mt-0.5 text-xs leading-snug text-gray-500">{r.note}</p> : null}
            </div>
          ))}
        </dl>
      </section>
      {allInputs ? (
        <section
          data-testid="studio-inputs-card"
          className={`flex min-h-0 flex-col rounded border border-hairline bg-panel ${open ? "flex-1" : "shrink-0"}`}
        >
          <div className="shrink-0 p-2">
            <button
              type="button"
              data-testid="studio-all-inputs"
              aria-expanded={open}
              onClick={() => setOpen((v) => !v)}
              className="w-full rounded border border-hairline bg-carbon px-2 py-1.5 text-xs text-gray-300 hover:border-signal hover:text-signal"
            >
              {open ? "Hide inputs" : allInputsLabel}
            </button>
            {open ? null : <p className="mt-1.5 text-xs leading-snug text-gray-500">{allInputsHint}</p>}
          </div>
          {open ? <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">{allInputs}</div> : null}
        </section>
      ) : null}
    </div>
  );
}
