/**
 * lib/readingProvenance.ts
 *
 * Every displayed handling or yaw reading has to say what produced it: the car, the tyre set and the aero.
 *
 * Why. On 17 December a peak-grip reading of 1.100 g was compared against a recorded 1.17 g and could not be
 * reconciled. The cause was aero inputs that were never recorded: on a 1500 kg car the same handling diagram
 * gives 1.050 g with no downforce and 1.200 g with ClA 1.40 m2. The app's yaw model carries no aero terms at
 * all, which is why its yaw time constant reproduced exactly while the other two figures moved.
 *
 * A number whose inputs are not on screen can be compared against a number from a different world. This module
 * exists so that cannot happen silently: a reading either states its car, tyres and aero, or it says it cannot
 * be compared with another run.
 */

export interface ReadingProvenance {
  /** Which car produced the reading, or a description of the generic page car. */
  car: string;
  /** Which tyre set: a named measured set, or the solver default, named as such. */
  tyres: string;
  /** Which aero: the Cl, Cd and frontal area, or "none". */
  aero: string;
}

export const UNKNOWN = "not stated";

/** True when every component of the reading is named. A reading that fails this is not comparable. */
export function readingIsComparable(p: Partial<ReadingProvenance>): boolean {
  return [p.car, p.tyres, p.aero].every((v) => typeof v === "string" && v.trim() !== "" && v.trim() !== UNKNOWN);
}

/** One line: car, tyres, aero. Never omits a component; an absent one reads "not stated". */
export function provenanceLine(p: Partial<ReadingProvenance>): string {
  const f = (v?: string) => (v && v.trim() !== "" ? v.trim() : UNKNOWN);
  return `Car: ${f(p.car)} · Tyres: ${f(p.tyres)} · Aero: ${f(p.aero)}`;
}

/** What a reading says about itself when it cannot name its inputs. */
export const INCOMPARABLE_READING =
  "This reading cannot name the car, tyre set or aero it came from, so it must not be compared with another run.";

/**
 * /yaw-dynamics' measured limit. Numbers are from the Alfa Romeo Giulia dataset (CC BY 4.0, on-track, 1 kHz)
 * against the app's own transient solver driven by the measured steer, 17 December: SWEEP_1 for the frequency
 * response, DWELL_1 and DWELL_2 for the sine-with-dwell limit manoeuvres. Reproduce with
 * scripts/validation/giulia/run.py, which verifies the dataset hashes before it compares anything.
 */
export const YAW_MODEL_LIMIT =
  "Linear single-track model, valid at small steer angles and below about 1 Hz. Against a measured Alfa Giulia " +
  "driven by the same steer input it matches yaw gain within 2% and phase within 3 deg at about 1.2 Hz. Above 2 Hz " +
  "it under-predicts gain by 13 to 23% and the car lags it by up to 50 deg. In the 0.7 Hz sine-with-dwell " +
  "manoeuvres it over-predicts peak yaw rate by 2.0 to 2.1x, because it has no tyre saturation. Both figures rest " +
  "on that car's published tyre set, which the dataset describes as estimated rather than measured; the car's own " +
  "numbers are measured.";

/**
 * /handling's understeer limit, same dataset: the measured car's gradient comes from quasi-steady segments of
 * eight laps (100,650 of 562,165 samples), K_us 2.216 deg/g, R2 0.85.
 */
export const HANDLING_UNDERSTEER_LIMIT =
  "Understeer gradient 0.20 deg/g for this car from its published tyre set, against 2.22 deg/g measured on the " +
  "same car. The 0.20 rests on an estimated tyre set, not a measured tyre; the 2.22 is measured. The model is not " +
  "validated for understeer: treat the gradient as an indicator of direction, not of magnitude.";

/**
 * The page shows two understeer numbers in the same units that are not the same quantity. The headline is the
 * mean of the per-point gradient over 0.08-0.35 G (handling_analysis.py:417-420). The 1 G reading is the
 * interpolated local gradient at 1 G (lib/handlingBalance.ts kusAtG). On the app's default car the local value
 * at 1 G is 0.645 deg/G against a band mean of 0.251 deg/G, a factor of 2.57, because the gradient itself grows
 * with lateral acceleration. Read as one quantity, that factor looks like a wrong number.
 */
export const LOCAL_GRADIENT_LABEL = "Understeer gradient at 1 G (local, deg/G)";
export const LINEAR_GRADIENT_NOTE =
  "The headline gradient is the mean over 0.08-0.35 G. The 1 G reading is the local gradient at 1 G. They are " +
  "different quantities in the same units: on the default car the local value at 1 G is 0.65 deg/G against a " +
  "band mean of 0.25 deg/G, about 2.6x, because the gradient grows with lateral acceleration.";
