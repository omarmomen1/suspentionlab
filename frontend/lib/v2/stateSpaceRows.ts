/**
 * Rows for the quarter-car "State-Space Summary" card.
 *
 * The coupled damping ratios are not always numbers. When a mode is overdamped
 * the solver has real poles and no damping ratio to report, so
 * `compute_modal_properties` returns `zeta_s`/`zeta_u` as `None` and the API
 * passes the null straight through. The card used to format them with
 * `.toFixed()` unconditionally, which threw
 * "Cannot read properties of null (reading 'toFixed')" and took the results
 * view down: at m_s=300, k_t=200000, MR=0.85 the sprung mode crosses zeta=1 at
 * about 6 112 N s/m (k_s=25 000) and 6 351 N s/m (k_s=35 000), so a damper of
 * 8 818 N s/m reached the card with both ratios null while 5 000 N s/m did not.
 *
 * Each ratio is formatted only when the solver returned a finite number, and
 * the card says the mode is overdamped otherwise. Nothing here invents, rounds
 * away or clamps a ratio the solver did not return.
 */
export interface StateSpaceInput {
  omega_n_s?: number | null;
  zeta_s?: number | null;
  zeta_u?: number | null;
  f_n_u?: number | null;
  k_w?: number | null;
}

export interface StateSpaceRow {
  label: string;
  val: string;
  color: string;
}

const ABSENT = "Not available";
const OVERDAMPED = "Not available (overdamped)";

const num = (v: number | null | undefined): number | null =>
  typeof v === "number" && Number.isFinite(v) ? v : null;

export function stateSpaceRows(r: StateSpaceInput): StateSpaceRow[] {
  const wn = num(r.omega_n_s);
  const zetaS = num(r.zeta_s);
  const zetaU = num(r.zeta_u);
  const fnU = num(r.f_n_u);
  const kw = num(r.k_w);

  return [
    { label: "Sprung ωₙ (coupled)", val: wn === null ? ABSENT : `${wn.toFixed(4)} rad/s`, color: "#C8F04B" },
    { label: "Sprung ζ (coupled)", val: zetaS === null ? OVERDAMPED : zetaS.toFixed(4), color: "#C8F04B" },
    {
      label: "Sprung ωd (coupled)",
      val: zetaS === null || wn === null
        ? OVERDAMPED
        : `${(wn * Math.sqrt(Math.max(0, 1 - zetaS ** 2))).toFixed(4)} rad/s`,
      color: "#D4D4D8",
    },
    { label: "Unsprung ωₙ (coupled)", val: fnU === null ? ABSENT : `${(fnU * 2 * Math.PI).toFixed(4)} rad/s`, color: "#C8F04B" },
    { label: "Unsprung ζ (coupled)", val: zetaU === null ? OVERDAMPED : zetaU.toFixed(4), color: "#D4D4D8" },
    { label: "k_w", val: kw === null ? ABSENT : `${kw.toFixed(0)} N/m`, color: "#D4D4D8" },
  ];
}
