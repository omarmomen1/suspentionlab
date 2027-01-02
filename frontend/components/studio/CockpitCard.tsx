"use client";

import { CockpitNumber } from "./viewMode";
import ProvenanceBadge from "../sim/ProvenanceBadge";
import { ledgerEntry } from "../../lib/numberLedger";

const TONE: Record<string, string> = {
  ok: "text-signal",
  warn: "text-signal",
  bad: "text-fault",
  plain: "text-white",
};

export interface CockpitCardProps {
  numbers: CockpitNumber[];
  /**
   * Why the cockpit is empty. A page whose request failed must not tell the reader to run
   * the solver: the default line is only right when a solver run is what is missing.
   */
  emptyMessage?: string;
}

/** How wide the grid is for a given number of values, and which cell has to span. */
function layout(count: number): { cols: 1 | 2 | 3; spanLast: boolean } {
  if (count <= 1) return { cols: 1, spanLast: false };
  if (count === 2) return { cols: 2, spanLast: false };
  if (count === 3) return { cols: 2, spanLast: true };
  if (count === 4) return { cols: 2, spanLast: false };
  if (count === 5) return { cols: 2, spanLast: true };
  if (count === 6) return { cols: 3, spanLast: false };
  return { cols: 3, spanLast: false };
}

/** The ledger's simulation row for a number, or undefined when the number is not one. */
function simulationEntry(id: string) {
  const entry = ledgerEntry(id);
  return entry?.cls === "SIMULATION" ? entry : undefined;
}

/** Long values shrink instead of wrapping: a value broken over two lines reads as two values. */
function valueClass(value: string): string {
  if (value.length > 14) return "text-sm";
  if (value.length > 8) return "text-base";
  return "text-lg";
}

/**
 * A value such as WITHIN_LIMITS has no space to break at, so a cell that is too narrow used to
 * split it mid-word. A break opportunity after each underscore lets it fold between words and
 * keeps the text itself unchanged.
 */
function wrapAtUnderscores(value: string) {
  const parts = value.split("_");
  if (parts.length === 1) return value;
  return parts.map((part, i) => (
    <span key={i}>
      {part}
      {i < parts.length - 1 ? <>_<wbr /></> : null}
    </span>
  ));
}

/**
 * The numbers that matter, as a card in the left column: label over value, unit beside it.
 * It handles one value or six, numbers or text, and it never leaves a hole in the grid.
 */
export default function CockpitCard({ numbers, emptyMessage }: CockpitCardProps) {
  // A page that has not run yet still shows its cockpit, empty and saying why. An absent card
  // reads as a missing feature; a card with dashes or zeros reads as a broken result.
  if (numbers.length === 0) {
    return (
      <section data-testid="studio-cockpit-card" className="rounded border border-hairline bg-panel" aria-label="Cockpit">
        <header className="flex items-center justify-between border-b border-hairline px-3 py-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">Cockpit</h2>
        </header>
        <p data-testid="studio-cockpit-empty" className="px-3 py-4 text-xs text-gray-400">
          {emptyMessage ?? "No numbers yet. Run the solver to fill the cockpit."}
        </p>
      </section>
    );
  }

  const { cols, spanLast } = layout(numbers.length);
  const gridCols = cols === 1 ? "grid-cols-1" : cols === 2 ? "grid-cols-2" : "grid-cols-3";

  return (
    <section data-testid="studio-cockpit-card" className="rounded border border-hairline bg-panel" aria-label="Cockpit">
      <header className="flex items-center justify-between border-b border-hairline px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">Cockpit</h2>
      </header>
      <dl data-testid="studio-numbers" className={`grid ${gridCols} gap-px bg-hairline`}>
        {numbers.map((n, i) => (
          <div
            key={n.id}
            title={n.hint}
            className={`min-w-0 bg-panel px-3 py-2.5 ${spanLast && i === numbers.length - 1 ? "col-span-2" : ""}`}
          >
            <dt className="text-xs uppercase leading-tight tracking-wide text-gray-500">
              {n.label}
              {n.provenance ? (
                <ProvenanceBadge
                  provenance={n.provenance}
                  reason={n.provenanceReason}
                  testId={`provenance-${n.id}`}
                  className="ml-1.5"
                />
              ) : null}
              {/* A page that knows its number's origin says so with the badge above. A page
                  that does not still gets the ledger's verdict: a number whose value moves
                  with an assumed constant is marked SIM rather than left looking measured. */}
              {!n.provenance && simulationEntry(n.id) ? (
                <span
                  data-testid={`simulation-${n.id}`}
                  title={`SIMULATION: ${simulationEntry(n.id)!.reason} Closes with: ${simulationEntry(n.id)!.closesWith}`}
                  className="ml-1.5 inline-block rounded border border-amber-500/50 px-1 py-px align-middle font-mono text-xs tracking-wide text-amber-300"
                >
                  SIM
                </span>
              ) : null}
            </dt>
            <dd className={`mt-1 flex flex-wrap items-baseline gap-x-1 font-mono leading-none tabular-nums ${TONE[n.tone ?? "ok"]} ${valueClass(n.value)}`}>
              <span className="min-w-0 break-normal">{wrapAtUnderscores(n.value)}</span>
              {n.unit ? <span className="text-xs font-normal text-gray-500">{n.unit}</span> : null}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
