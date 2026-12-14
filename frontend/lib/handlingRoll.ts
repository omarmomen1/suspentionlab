/**
 * Roll stiffness and the track width it was computed on.
 *
 * The page derived front and rear roll stiffness from spring rate, ARB rate and track, then
 * showed the two numbers and the front share without ever showing the track they came from.
 * Track was seeded from the workspace vehicle (the class-typical 1.62 m) and there was no
 * control for it, so the figures looked like properties of the car when they were partly a
 * property of an assumption the page never let anyone see or change.
 *
 * Both halves of that are fixed here: the arithmetic lives in one place, and the track that
 * produced a figure is returned with it so the page can print it beside the number.
 */

export interface RollInputs {
  K_spring_f: number;
  K_spring_r: number;
  K_arb_f: number;
  K_arb_r: number;
  tw_f: number;
  tw_r: number;
  /** Fallback share used only when both roll stiffnesses are zero. */
  roll_dist?: number;
}

/** Front roll stiffness, Nm/rad: half the spring rate times track squared, plus the bar. */
export function rollStiffnessFront(p: RollInputs): number {
  return 0.5 * p.K_spring_f * p.tw_f * p.tw_f + p.K_arb_f;
}

/** Rear roll stiffness, Nm/rad. */
export function rollStiffnessRear(p: RollInputs): number {
  return 0.5 * p.K_spring_r * p.tw_r * p.tw_r + p.K_arb_r;
}

/**
 * Front share of roll stiffness. With both stiffnesses at zero there is no ratio to compute,
 * so the page's own roll_dist input stands, which is the one case where the share is a typed
 * assumption rather than a derived number.
 */
export function rollDistribution(p: RollInputs): number {
  const front = rollStiffnessFront(p);
  const rear = rollStiffnessRear(p);
  if (front + rear <= 0) return p.roll_dist ?? 0.5;
  return front / (front + rear);
}

/**
 * The label the numbers panel gives the typed roll_dist input.
 *
 * The panel prints two shares: "Roll distribution", computed from the spring and ARB rates, and the
 * typed roll_dist, which is only consulted when both roll stiffnesses are zero. Unlabelled, the
 * second reads as a second opinion on the first, and a reader who changes an anti-roll bar watches
 * it sit still: measured on master, a rear bar of 10000 to 20000 moves the computed share from
 * 54.68% to 50.00% and leaves the typed input exactly where it was typed.
 */
export const ROLL_DISTRIBUTION_COMPUTED_LABEL =
  "Roll distribution (computed from springs and anti-roll bars)";

export const ROLL_DISTRIBUTION_INPUT_LABEL =
  "Roll distribution input (used only when both roll stiffnesses are zero)";

/** Explain a visible difference between the typed fallback and the active computed share. */
export function rollDistributionRelationshipNote(p: RollInputs): string | undefined {
  const typed = ((p.roll_dist ?? 0.5) * 100).toFixed(1);
  const effective = (rollDistribution(p) * 100).toFixed(1);
  const rollStiffness = rollStiffnessFront(p) + rollStiffnessRear(p);
  if (rollStiffness <= 0 || typed === effective) return undefined;
  const usage = p.K_arb_f !== 0 || p.K_arb_r !== 0
    ? "not used while either anti-roll bar is non-zero"
    : "used only when both roll stiffnesses are zero";
  return `${typed}% typed; ${usage}. Effective ${effective}%.`;
}

/** One source for the computed and typed roll-distribution rows shown on /handling. */
export function rollDistributionReadout(p: RollInputs) {
  const computed = (rollDistribution(p) * 100).toFixed(1);
  return {
    computed: { label: ROLL_DISTRIBUTION_COMPUTED_LABEL, value: computed },
    input: {
      label: ROLL_DISTRIBUTION_INPUT_LABEL,
      value: ((p.roll_dist ?? 0.5) * 100).toFixed(1),
      note: rollDistributionRelationshipNote(p),
    },
  };
}

/** The track the figures were computed on, as the page prints it. */
export function trackUsedLabel(p: RollInputs): string {
  return `track ${p.tw_f.toFixed(2)} / ${p.tw_r.toFixed(2)} m`;
}

/** A derived figure with the track it came from, e.g. "59366 Nm/rad on 1.62 m". */
export function withTrack(value: number, track: number): string {
  return `${value.toFixed(0)} Nm/rad on ${track.toFixed(2)} m`;
}
