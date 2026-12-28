/**
 * lib/lapSimNumbersNote.ts — what the Numbers column says about a run whose figures are not a lap's.
 *
 * The lap-time cell and the banner above say NOT CONVERGED, or LAP INCOMPLETE. Directly under them
 * the column still prints a top speed, an average speed, a peak lateral g and a front LLTD, and
 * those read exactly like the numbers of a lap. They are not.
 *
 * Withholding them was the other option, and it is worse - it hides that the solver ran at all, and
 * the numbers do describe something real. So the column keeps them and says what they are.
 *
 * Two ways a run fails to be a lap, and they are not the same claim: the cyclic boundary never
 * closed, and the lap never finished. A run can do both. The note covers all three cases with one
 * paragraph rather than stacking two sentences that would say "not a lap" twice.
 *
 * The size of the miss is in the sentence, not in a row below it: a reader who has to scroll to find
 * out how badly the loop missed will not scroll. The residual is a velocity difference in m/s -
 * `abs(v_sol[0] - v_sol[-1])` in lap_sim.py - so the sentence quotes it in m/s, the same unit the row
 * uses. (The wire field is still named `closure_residual_ms`; that rename is a separate change and
 * does not gate this sentence.)
 */
export interface RunFacts {
  /**
   * The solver's own verdict, or null when the server said nothing about convergence. Null is not
   * false: a run whose verdict is unknown has not claimed that its loop failed to close, and a note
   * that says so would be the same kind of lie as a fabricated zero.
   */
  converged: boolean | null;
  /** False when the lap did not finish. */
  completed: boolean;
  /**
   * The wire's own machine-readable verdict on whether these numbers describe a cyclic lap:
   * false when they do not, undefined when the server said nothing. A non-cyclic run and a run
   * that failed to converge are different claims, so the note names whichever the run made.
   */
  cyclic?: boolean | null;
  /** Velocity mismatch the cyclic iteration stopped on, in m/s. */
  closure_residual_ms?: number | null;
  cyclic_passes_used?: number | null;
}

/** m/s at three significant figures, so 0.0031 stays legible and 6.7741 reads as 6.77. */
export function formatGapMs(value: number): string {
  if (!Number.isFinite(value)) return `${value} m/s`;
  return `${Number(value.toPrecision(3))} m/s`;
}

/**
 * The sentence the Numbers column carries when the figures below it are not a completed lap's.
 * Undefined for a run that both converged and completed: there is nothing to caveat.
 */
export function numbersNote(run: RunFacts): string | undefined {
  const { converged, completed } = run;
  const notCyclic = run.cyclic === false;
  if (converged === true && completed && !notCyclic) return undefined;
  // Nothing is claimed about a loop nobody reported on, and a finished, cyclic lap has nothing to
  // caveat. Unknown stays unknown: null and undefined are not false.
  if (converged !== false && completed && !notCyclic) return undefined;
  const loopFailed = converged === false;

  const passes =
    run.cyclic_passes_used != null && run.cyclic_passes_used > 0
      ? run.cyclic_passes_used
      : null;
  const gap =
    run.closure_residual_ms != null && Number.isFinite(run.closure_residual_ms)
      ? formatGapMs(run.closure_residual_ms)
      : null;

  let clause: string;
  if (loopFailed && !completed) {
    const miss = gap
      ? `${gap} gap${passes ? ` after ${passes} passes` : ""}`
      : passes
        ? `still open after ${passes} passes`
        : null;
    clause = `The loop did not close${miss ? `: ${miss}` : ""}, and the lap never finished`;
  } else if (loopFailed) {
    const miss = gap
      ? `${gap} gap${passes ? ` after ${passes} passes` : ""}`
      : passes
        ? `still open after ${passes} passes`
        : null;
    clause = `The loop did not close${miss ? `: ${miss}` : ""}`;
  } else if (notCyclic) {
    clause = "The run is not a cyclic lap";
  } else {
    clause = "The lap never finished";
  }

  return `Not a lap. ${clause}. These figures are the solver's numbers, not a completed lap's.`;
}

/**
 * The aero figures on this page are inputs, not measurements of the car.
 *
 * The Numbers column prints "Downforce Cl" and "Drag Cd" beside tyre grip and spring rates, which
 * reads as a property of the vehicle rather than as an assumption. ApexSim labels the same inputs
 * as an unmeasured reference estimate, and this page has no basis to claim more.
 *
 * It also defuses a trap: Cd here is dimensionless and is multiplied by the frontal area, so the
 * drag area is Cd x area. A published CdA in m2 for the same car is the same order of magnitude and
 * a different quantity, and a reader who takes 0.70 here for the published 0.70 would be wrong about
 * what the page is doing.
 */
export function aeroAssumptionNote(p: { cl: number; cd: number; frontal_area: number }): string {
  const dragArea = p.cd * p.frontal_area;
  return (
    `Aero is an unmeasured reference estimate, not wind-tunnel truth: Cl ${p.cl.toFixed(2)} and ` +
    `Cd ${p.cd.toFixed(2)} are assumed, with no ride-height dependence. Cd is dimensionless, so the drag ` +
    `area here is Cd x ${p.frontal_area.toFixed(2)} m2 = ${dragArea.toFixed(2)} m2; a published CdA in m2 ` +
    `for the same car is a different quantity, and this page does not use it.`
  );
}
