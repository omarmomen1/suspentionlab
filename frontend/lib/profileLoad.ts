/**
 * lib/profileLoad.ts
 *
 * Which saved setups a studio page may load.
 *
 * The Garage hands every saved setup a "Load Setup" link, and each page reads the
 * profile's params and merges them into its own state. The four models share field
 * names and defaults but not their meaning: m_uf is the total for the axle on
 * /half-car and one corner on /full-car, so a setup built for one page and opened in
 * the other describes a different car - a 40 kg half-car axle load becomes 160 kg of
 * unsprung mass on the four-corner model. The Garage routes by vehicle_type, but the
 * page's ?load= handler merged whatever arrived, so one hand-edited or stale URL was
 * enough.
 *
 * This decides, in one place, whether the page may merge a profile's params at all.
 */

export const PAGE_VEHICLE_TYPE = {
  "quarter-car": "QUARTER_CAR",
  "half-car": "HALF_CAR",
  "full-car": "FULL_CAR",
} as const;

export type LoadablePage = keyof typeof PAGE_VEHICLE_TYPE;

const VEHICLE_LABEL: Record<string, string> = {
  QUARTER_CAR: "quarter car (2-DOF)",
  HALF_CAR: "half car (4-DOF)",
  FULL_CAR: "full car (7-DOF)",
};

/** What one page's copy of a shared field name means, for the refusal message. */
const BASIS_NOTE: Record<string, string> = {
  HALF_CAR: "Unsprung mass, spring rate, damping and tyre stiffness on a half-car setup are totals for the axle.",
  FULL_CAR: "Unsprung mass, spring rate, damping and tyre stiffness on a full-car setup are per corner.",
  QUARTER_CAR: "A quarter-car setup holds one corner of the car.",
};

export interface LoadableProfile {
  name?: string | null;
  vehicle_type?: string | null;
}

export type ProfileLoadVerdict =
  | { load: true }
  | { load: false; message: string };

/**
 * Whether `profile` may be merged into `page`'s params.
 *
 * Anything that is not an exact type match is refused rather than merged: a profile
 * with no type at all is a profile nobody can vouch for, and merging it is how a
 * silently wrong car reaches a solver.
 */
export function decideProfileLoad(page: LoadablePage, profile: LoadableProfile): ProfileLoadVerdict {
  const expected = PAGE_VEHICLE_TYPE[page];
  const actual = String(profile.vehicle_type ?? "").trim().toUpperCase();
  if (actual === expected) return { load: true };

  const name = profile.name ? `"${profile.name}"` : "This setup";
  const what = actual
    ? `a ${VEHICLE_LABEL[actual] ?? actual} setup`
    : "a setup with no vehicle type";
  const note = BASIS_NOTE[actual] ? ` ${BASIS_NOTE[actual]} This page takes the same fields differently.` : "";
  return {
    load: false,
    message: `${name} is ${what} and cannot be loaded here.${note}`,
  };
}
