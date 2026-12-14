/**
 * lib/v2/studioVehicleLabel.ts
 *
 * The status bar names one vehicle for the whole workspace, but each studio
 * loads its own parameter set. /handling seeds mass, CG height and track from
 * the workspace vehicle and then uses its own springs and anti-roll bars.
 * /full-car runs its own preset: 1200 kg sprung, 40 kg unsprung per corner,
 * 2.6 m wheelbase, 50/50 distribution. /14dof runs the solver's built-in
 * default car. So the same header label describes three different cars.
 *
 * Each studio now names the parameter set it actually loads, built from the
 * same values it sends to the solver, so the label cannot drift away from the
 * run. These are pure functions so the numbers can be tested directly.
 */

export interface FullCarLabelParams {
  m_s: number;
  m_uf: number;
  m_ur: number;
  weight_dist: number;
}

export interface HandlingLabelParams {
  m: number;
  h_cg: number;
  tw_f: number;
  /**
   * The workspace vehicle's own name, which is where its provenance lives - the seeded vehicle is
   * called "GT3 class-typical baseline (not measured)". The strip used to say "Handling model" and
   * nothing else, while the assumption notice three lines below said the vehicle was not measured,
   * so the qualifier existed on the page and was missing from the label a reader meets first.
   */
  vehicleName?: string | null;
}

export interface StudioVehicleLabel {
  name: string;
  version: string;
  note: string;
}

/** Total mass the 7-DOF model's static corner loads are computed from, in kg. */
export function fullCarTotalMassKg(p: FullCarLabelParams): number {
  return p.m_s + 2 * p.m_uf + 2 * p.m_ur;
}

export function fullCarVehicleLabel(p: FullCarLabelParams): StudioVehicleLabel {
  const total = fullCarTotalMassKg(p);
  return {
    name: "7-DOF full-car model",
    version: `${total} kg total (${p.m_s} kg sprung) / ${p.weight_dist}% front`,
    note: "the 7-DOF model's own parameter set, not the workspace vehicle",
  };
}

export function handlingVehicleLabel(p: HandlingLabelParams): StudioVehicleLabel {
  const vehicle = (p.vehicleName ?? "").trim();
  return {
    name: vehicle ? `Handling model - ${vehicle}` : "Handling model",
    version: `${p.m} kg / CG ${p.h_cg} m / track ${p.tw_f} m`,
    note: "mass, CG height and track seeded from the workspace vehicle; springs and anti-roll bars are the handling model's own defaults",
  };
}
