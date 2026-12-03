/**
 * lib/v2/lap14Track.ts
 *
 * The test track the 14-DOF page builds from its four form numbers: a straight
 * run with one constant-radius corner on flat ground.
 *
 * The solver takes an arbitrary curvature profile, so a straight is a legal
 * input: every curvature zero. The form has to be able to say that, otherwise
 * the page cannot express a case the solver handles. A corner window whose
 * start equals its end means no corner at all, which is a straight.
 *
 * Kept out of the page component so the geometry rules can be tested directly.
 */

export interface Lap14Form {
  length: string;
  radius: string;
  cornerStart: string;
  cornerEnd: string;
}

export interface Lap14Track {
  distances: number[];
  curvatures: number[];
  elevations: number[];
  bank_angles: number[];
  /** True when the corner window is empty, so the whole track is straight. */
  straight: boolean;
}

export type Lap14TrackResult = Lap14Track | { error: string };

const STEP_M = 5;

export function buildTrack(f: Lap14Form): Lap14TrackResult {
  const length = Number(f.length);
  const radius = Number(f.radius);
  const a = Number(f.cornerStart);
  const b = Number(f.cornerEnd);
  if (![length, radius, a, b].every(Number.isFinite)) return { error: "Every field must be a number." };
  if (length < 50) return { error: "Track length must be at least 50 m." };
  if (radius < 15) return { error: "Corner radius must be at least 15 m." };
  if (!(a >= 0 && b >= a && b <= length)) {
    return { error: "The corner must not end before it starts, and it must sit inside the track." };
  }
  const straight = b === a;
  const n = Math.floor(length / STEP_M) + 1;
  const distances = Array.from({ length: n }, (_, i) => i * STEP_M);
  return {
    distances,
    curvatures: distances.map((d) => (!straight && d >= a && d <= b ? 1 / radius : 0)),
    elevations: distances.map(() => 0),
    bank_angles: distances.map(() => 0),
    straight,
  };
}
