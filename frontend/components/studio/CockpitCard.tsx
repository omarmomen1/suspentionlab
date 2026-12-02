"use client";

import { CockpitNumber } from "./viewMode";

const TONE: Record<string, string> = {
  ok: "text-signal",
  warn: "text-warning",
  bad: "text-fault",
  plain: "text-white",
};

export interface CockpitCardProps {
  numbers: CockpitNumber[];
}

/**
 * The four numbers that matter, as a 2x2 card in the left column.
 * This is the mock's cockpit: label over value, unit beside it, no chrome of its own.
 */
export default function CockpitCard({ numbers }: CockpitCardProps) {
  if (numbers.length === 0) return null;
  return (
    <section data-testid="studio-cockpit-card" className="rounded border border-hairline bg-panel" aria-label="Cockpit">
      <header className="flex items-center justify-between border-b border-hairline px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">Cockpit</h2>
      </header>
      <dl data-testid="studio-numbers" className="grid grid-cols-2 gap-px bg-hairline">
        {numbers.map((n) => (
          <div key={n.id} className="bg-panel px-3 py-2.5" title={n.hint}>
            <dt className="text-xs uppercase leading-tight tracking-wide text-gray-500">{n.label}</dt>
            <dd className={`mt-1 font-mono text-lg leading-none tabular-nums ${TONE[n.tone ?? "ok"]}`}>
              {n.value}
              {n.unit ? <span className="ml-1 text-xs font-normal text-gray-500">{n.unit}</span> : null}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
