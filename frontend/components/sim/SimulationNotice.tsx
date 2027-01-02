"use client";

/**
 * components/sim/SimulationNotice.tsx — the strip that says a page's numbers are a
 * simulation, and what would stop them being one.
 *
 * It reads lib/numberLedger.ts for the current route and prints nothing when the page
 * declares no numbers or none of them is a simulation. The numbers it names are the ones
 * the cockpit marks SIM, so the strip and the badges cannot disagree: both come from the
 * same ledger.
 *
 * A page can be mixed. Lap sim is eight simulations and one arithmetic balance, so the
 * count is printed ("8 of 9 numbers") and the measured and derived ones are not named.
 * The list is collapsed by default: a permanent banner has to be one line, and the reader
 * who wants the detail gets every number, its reason and the measurement that would close
 * it, without leaving the page.
 */

import { usePathname } from "next/navigation";

import { pageEvidence } from "../../lib/numberLedger";

/** "apexsim.number.min_plank_clearance" -> "min plank clearance". */
function humanize(id: string): string {
  const last = id.split(".").pop() ?? id;
  return last.replace(/_/g, " ");
}

export default function SimulationNotice() {
  const pathname = usePathname() ?? "/";
  // Trailing slashes are not part of the route identity.
  const route = pathname.replace(/\/+$/, "") || "/";
  const evidence = pageEvidence(route);
  if (!evidence || evidence.simulation.length === 0) return null;

  const count = evidence.simulation.length;
  return (
    <aside
      data-testid="simulation-notice"
      aria-label="What this page's numbers rest on"
      className="border-b border-amber-500/30 bg-amber-950/20 px-4 py-2 text-xs leading-relaxed text-amber-100"
    >
      <details className="group">
        <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-2 gap-y-1 [&::-webkit-details-marker]:hidden">
          <span className="rounded border border-amber-500/50 px-1 py-px font-mono text-xs tracking-wide text-amber-300">
            SIMULATION
          </span>
          <span>
            {count} of {evidence.total} {evidence.total === 1 ? "number" : "numbers"} on this page{" "}
            {count === 1 ? "is" : "are"} model output with no measured check behind{" "}
            {count === 1 ? "it" : "them"}.
          </span>
          <span className="text-amber-200/80 underline decoration-amber-400/40 underline-offset-2 group-open:no-underline">
            What would close {count === 1 ? "it" : "them"}
          </span>
        </summary>
        <ul className="mt-2 space-y-1.5">
          {evidence.simulation.map((entry) => (
            <li key={entry.id} data-testid={`simulation-gap-${entry.id}`} className="max-w-4xl">
              <span className="font-mono text-xs text-amber-200">{humanize(entry.id)}</span>
              <span className="text-amber-100/90"> — {entry.reason} </span>
              <span className="text-amber-200/70">Closes with: {entry.closesWith}</span>
            </li>
          ))}
        </ul>
      </details>
    </aside>
  );
}
