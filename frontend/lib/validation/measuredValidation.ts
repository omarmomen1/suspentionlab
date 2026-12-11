/**
 * lib/validation/measuredValidation.ts — the measured-data block on the landing page.
 *
 * Three statements about one car, in this order: what the car is, what the engine reproduces
 * about it, and what the engine gets wrong about it. The block is not a tick list and it is not
 * a scoreboard: there is no total, and the two rows that carry evidence are kept apart from the
 * three that only prove the wiring.
 *
 * Wording rules this file exists to keep:
 *  - A reference built as a formula on measured inputs is never called a measurement. "3 917 N
 *    from m a_y h / t on the measured mass, CG height and track" is arithmetic on a measured car,
 *    which is a real thing to know and is not the same thing as a measured 3 917 N.
 *  - The harness's internal kind MEASURED_ONLY means "depends only on measured inputs". That is a
 *    statement about dependence, not about the reference being measured, and the label never
 *    reaches the page.
 *  - The seven measured inputs are not checks. Nothing is computed in them. They say the
 *    validation car is representative of its class, so they are one sentence about the car.
 *
 * Numbers are a snapshot: they were produced by `scripts/validation/measured_vehicle_check.py
 * --part a` on 5967d1ac and nothing regenerates this file. `.github/workflows/measured-data.yml` runs
 * the dataset tests and the producers, but it does not run this script and it does not rewrite these
 * rows, so no build after 5967d1ac has re-checked them. The page therefore says "produced on", never
 * "re-run on the current build": the second claim is false the moment the next deploy lands.
 */

export type EvidenceStatus = "REPRODUCES" | "WRONG" | "CANNOT_RUN";

export interface EvidenceRow {
  id: string;
  quantity: string;
  /** What the row is checked against, in words that say what kind of thing it is. */
  reference: string;
  referenceKind: string;
  model: string;
  difference: string;
  status: EvidenceStatus;
  note: string;
}

export interface WiringGuard {
  id: string;
  quantity: string;
  reference: string;
  model: string;
}

export const THE_CAR = {
  name: "1998 Honda Civic 2-door",
  source: "NHTSA Vehicle Inertial Measurements, VIMF entry 452",
  measuredInputs:
    "mass 1143.8 kg, wheelbase 2.621 m, front track 1.471 m, rear track 1.468 m, CG height 0.513 m, front weight 0.604, pitch 1617, roll 365 and yaw 1785 kg·m²",
  classStatement:
    "All seven measured inputs fall inside the range spanned by the six measured cars in the same NHTSA file, so this is a representative car of its class and not a convenient one.",
  assumptionNote:
    "Springs, dampers, ARB rates, tyre coefficients, unsprung mass, aero and powertrain are not in the NHTSA file. One fixed generic C-segment set is used for all of them, stated once in the harness and never tuned to make a check agree.",
  build: "5967d1ac",
  /** Said on the page: a snapshot, not a value that follows the build. */
  buildNote: "the numbers were produced on this commit and have not been re-run since",
  command: "python scripts/validation/measured_vehicle_check.py --part a",
} as const;

/** The only two rows on this block that read as a check. */
export const EVIDENCE_ROWS: EvidenceRow[] = [
  {
    id: "FC.llt_1g",
    quantity: "Lateral load transfer at 1 g",
    reference: "3 917 N",
    referenceKind: "CLOSED FORM ON MEASURED INPUTS",
    model: "3 916 N",
    difference: "-0.02%",
    status: "REPRODUCES",
    note: "m a_y h / t built from the measured mass, CG height and track, so the reference is arithmetic on the car rather than a number recorded from it. The 0.02% is a real difference and it has a cause: the closed form assumes a rigid car, and the solver carries roll compliance.",
  },
  {
    id: "AX.static_sum",
    quantity: "Corner-load sum on a flat circle",
    reference: "11 220 N",
    referenceKind: "CLOSED FORM ON MEASURED INPUTS",
    model: "11 217 N",
    difference: "-0.03%",
    status: "REPRODUCES",
    note: "Mass times gravity on the measured mass. ApexSim reaches the same number by its own path through the corner loads rather than through the closed form, which is what makes the 0.03% worth printing.",
  },
];

/**
 * Exactly zero delta, so the rows prove the measured inputs reach the right place and nothing
 * more. They are not evidence about the car and they are not counted with the rows above.
 */
export const WIRING_GUARDS: WiringGuard[] = [
  { id: "LS.static_sum", quantity: "lap_sim static corner-load sum", reference: "11 220 N", model: "11 220 N" },
  { id: "LS.front_share", quantity: "lap_sim static front weight fraction", reference: "0.604", model: "0.604" },
  { id: "LS.long_transfer", quantity: "lap_sim front axle load lost at 0.5 g braking", reference: "1 098 N", model: "1 098 N" },
];

export interface WrongItem {
  id: string;
  title: string;
  status: "DEFECT" | "CANNOT_RUN" | "PARTIAL";
  detail: string;
}

/** What the engine gets wrong about this car, and the datasets it cannot be checked against. */
export const WRONG_ITEMS: WrongItem[] = [
  {
    id: "handling-diagram",
    title: "The handling page calls an understeering car neutral",
    status: "DEFECT",
    detail:
      "On the KIT IONIQ 5 the model puts the understeer gradient at -0.23 deg/g where the car measures +1.33, and a plus or minus 0.3 deg/g deadband hides the difference. The likely cause is an assumed front cornering stiffness of 120 000 N/rad where the measured car is about 24 000. On the same page, and for the same reason, the static front weight fraction of the Civic comes out at 0.5895 against the measured 0.604, a 2.41% miss at a 0.5% bar, because the handling model carries one a/b pair and splits unsprung mass 50/50 by axle count. The handling page now states that the gradient and the peak lateral acceleration come from a default tyre set rather than a measured one, but it still does not show the band.",
  },
  {
    id: "ioniq",
    title: "The IONIQ 5 cannot appear as a validation at all",
    status: "CANNOT_RUN",
    detail:
      "Its dataset was never committed to the repository and cannot be re-run, so what it supports is a defect disclosure on the handling page rather than a validation row here.",
  },
  {
    id: "stanford",
    title: "Stanford's Golf lap is a dated, partial result",
    status: "PARTIAL",
    detail:
      "A blind 14-DOF replay of a measured Thunderhill lap on the 5 December build: yaw rate correlates 0.75 to 0.98, and the model under-predicts lateral acceleration, correlation 0.03 at 0.5 s rising to 0.58 at 5 s. The 200 MB dataset was never committed, so it cannot be re-run on current physics and it is not presented as current.",
  },
];

/** What the harness refuses to score, with the reason it gives. */
export const NOT_TESTABLE = [
  "tyre model (no measured tyre data in the repository)",
  "kinematics, roll centres and camber",
  "damper model",
  "powertrain, gear and ERS",
  "aero map",
  "per-wheel vertical loads",
  "optimiser, Monte Carlo and setup score",
] as const;
