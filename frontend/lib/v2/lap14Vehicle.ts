/**
 * lib/v2/lap14Vehicle.ts
 *
 * The vehicle the 14-DOF page actually solves.
 *
 * The page sends no vehicle block with its run, so the API builds
 * DynamicVehicleParams from its own defaults: mass_kg = 800.0 kg in
 * physics/dynamic_lap_sim.py (710 kg sprung plus 4 x 22.5 kg unsprung), with
 * that file's default springs, aero, gearing and tyre coefficients. The
 * workspace vehicle selection never reaches this page, so the header must not
 * claim it does.
 *
 * The page could not honestly run the workspace's GT3 either: the workspace
 * holds mass, wheelbase, track and CG height, and nothing about powertrain,
 * tyre coefficients, wheel radius or unsprung masses, so a run built from it
 * would be a 1320 kg body on the default car's tyres and gearing. That car
 * exists nowhere, so the page states the car it really runs instead.
 *
 * tests/lap14Vehicle.test.ts pins the mass against the solver source, so this
 * label cannot drift away from the model.
 */
export const LAP14_VEHICLE = {
  name: "14-DOF solver default",
  version: "800 kg",
  note: "the solver's built-in default car, not the workspace vehicle",
} as const;

/** Mass of the solver's default vehicle, in kg, as declared in dynamic_lap_sim.py. */
export const LAP14_DEFAULT_MASS_KG = 800;
