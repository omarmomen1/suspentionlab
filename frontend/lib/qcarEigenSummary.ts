/**
 * lib/qcarEigenSummary.ts — the State-Space Summary rows the quarter-car page shows.
 *
 * The coupled 4-state eigenvalues turn real when the damping is high enough, and the
 * solver then reports no damping ratio at all: the API sends null for zeta_s and zeta_u.
 * This card rendered zeta_u as a number, so a damper of 8,818 N s/m threw while the page
 * was drawing ("cannot read properties of null") instead of saying the mode is overdamped.
 *
 * Both ratios now go through the same guard, and the row a reader sees names the state
 * rather than a number that does not exist.
 */
export type EigenSummaryInput = {
  omega_n_s: number;
  zeta_s: number | null;
  f_n_u: number;
  zeta_u: number | null;
  k_w: number;
};

export type EigenSummaryRow = { label: string; val: string; color: string };

/** What the card says when a damping ratio does not exist, because the mode is overdamped. */
export const OVERDAMPED = "Not available (overdamped)";

const isNumber = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

const fixed = (value: unknown, decimals: number, unit = ""): string =>
  isNumber(value) ? `${value.toFixed(decimals)}${unit}` : OVERDAMPED;

export function eigenSummaryRows(r: EigenSummaryInput): EigenSummaryRow[] {
  const hasZetaS = isNumber(r.zeta_s);
  const zetaS = hasZetaS ? (r.zeta_s as number) : null;
  return [
    { label: "Sprung ωₙ (coupled)", val: fixed(r.omega_n_s, 4, " rad/s"), color: "#C8F04B" },
    { label: "Sprung ζ (coupled)", val: hasZetaS ? zetaS!.toFixed(4) : OVERDAMPED, color: "#C8F04B" },
    {
      label: "Sprung ωd (coupled)",
      val: hasZetaS ? `${(r.omega_n_s * Math.sqrt(Math.max(0, 1 - zetaS! ** 2))).toFixed(4)} rad/s` : OVERDAMPED,
      color: "#D4D4D8",
    },
    { label: "Unsprung ωₙ (coupled)", val: fixed(r.f_n_u * 2 * Math.PI, 4, " rad/s"), color: "#C8F04B" },
    { label: "Unsprung ζ (coupled)", val: fixed(r.zeta_u, 4), color: "#D4D4D8" },
    { label: "k_w", val: fixed(r.k_w, 0, " N/m"), color: "#D4D4D8" },
  ];
}
