/**
 * lib/v2/lap14Vehicle.ts
 *
 * The vehicle the 14-DOF page actually solves.
 *
 * The page sends no vehicle block, so the route (lap_sim_routes.py,
 * _build_dynamic_vehicle_params) builds the car from the lap-sim defaults in
 * physics/lap_sim.py (MassProperties, AeroMap, PowertrainModel,
 * SuspensionConfig) and copies them into DynamicVehicleParams. It is NOT the
 * DynamicVehicleParams dataclass default in dynamic_lap_sim.py: the two differ
 * in springs, ARB, Cl, Cd, frontal area, CG height, rev limit and gearing.
 * An earlier label described the dataclass default and was wrong.
 *
 * Only the mass is stated here, because it is the one number checked against
 * the route's source. Every other value is set by the backend and may change
 * there, so the page lists none of them. A wrong table is worse than no table.
 *
 * tests/lap14Vehicle.test.ts pins the mass against lap_sim.py and checks the
 * route still builds the car from those defaults.
 */
export const LAP14_VEHICLE = {
  name: "Lap-sim default car",
  version: "800 kg",
  note: "values are set by the backend, not the workspace vehicle",
} as const;

/** Mass of the car the route builds, in kg, as declared in lap_sim.py MassProperties. */
export const LAP14_DEFAULT_MASS_KG = 800;
