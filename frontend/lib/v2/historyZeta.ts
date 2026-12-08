/**
 * What the history list prints for a saved run's damping ratio.
 *
 * `saveSimulationToHistory` used to store `(results.zeta_s as number) ?? 0`, so a
 * run whose solver reported no damping ratio came back as "zeta: 0.00" in the
 * history list. Zero is a real value - no damping at all - and must not stand in
 * for a ratio nobody reported.
 *
 * The three states are different facts and the list says which one it has:
 *   number   the ratio the solver returned
 *   null     the solver returned null, which it does when a coupled mode is
 *            overdamped (real poles, no ratio to report)
 *   absent   this run carried no damping ratio at all (the full-car, half-car and
 *            handling results do not have the field)
 */
export function historyZetaLabel(zeta: number | null | undefined): string {
  if (typeof zeta === "number" && Number.isFinite(zeta)) return zeta.toFixed(2);
  if (zeta === null) return "overdamped";
  return "N/A";
}
