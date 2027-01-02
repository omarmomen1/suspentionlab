/**
 * What this run's drive layout changes, and what it must not change.
 *
 * The lap engine limits traction by the axle or axles the manifest says the engine drives, so a
 * drive layout moves traction-limited exit speed and the lap time. It does not move steady-state
 * lateral grip: the cornering limit is evaluated with no drive force on the tyres, which is why a
 * skidpad run returned the same peak lateral g with the drive force on and off.
 *
 * Every sentence here comes from the run (apexsim/router.py -> VehicleTruthManifest.drive_basis),
 * not from this component, so a manifest that states no layout, or an all-wheel-drive car with no
 * stated split, changes the text without anyone editing it. There is no card before a run: the
 * allocation belongs to a solved car, and inventing one from the manifest would be a guess about
 * which axle is working.
 */
import type { DriveBasis } from "../../lib/apexsimClient";

const LAYOUT_NAME: Record<string, string> = {
  FWD: "Front-wheel drive",
  RWD: "Rear-wheel drive",
  AWD: "All-wheel drive",
  NOT_STATED: "Not stated",
};

export function driveLayoutRows(basis: DriveBasis | null | undefined): Array<{ label: string; value: string }> {
  if (!basis) return [];
  const provenance = basis.provenance ? ` (${basis.provenance}${basis.source_ref ? `: ${basis.source_ref}` : ""})` : "";
  return [
    { label: "Drive layout", value: `${LAYOUT_NAME[basis.layout] ?? basis.layout}${provenance}` },
    { label: "Traction limit", value: basis.traction_allocation },
  ];
}

export default function DriveLayoutNotice({ basis }: { basis: DriveBasis | null | undefined }) {
  const rows = driveLayoutRows(basis);
  if (!basis || rows.length === 0) return null;
  return (
    <section
      data-testid="apexsim-drive-layout"
      className="rounded border border-hairline bg-panel p-3"
      aria-label="Drive layout"
    >
      <h3 className="font-[var(--font-display)] text-xs font-bold uppercase tracking-wider text-white">
        Drive layout
      </h3>
      <dl className="mt-2 space-y-1 text-xs">
        {rows.map((row) => (
          <div key={row.label} className="flex items-baseline justify-between gap-3">
            <dt className="shrink-0 text-gray-400">{row.label}</dt>
            <dd className="text-right font-mono text-gray-100">{row.value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs leading-snug text-zinc-400">
        <span className="text-zinc-300">Changes: </span>
        {basis.changes}
      </p>
      <p className="mt-1 text-xs leading-snug text-zinc-400">
        <span className="text-zinc-300">Does not change: </span>
        {basis.does_not_change}
      </p>
      <p className="mt-1 text-xs leading-snug text-zinc-400">
        <span className="text-zinc-300">Not modelled: </span>
        {basis.not_modelled}
      </p>
    </section>
  );
}
