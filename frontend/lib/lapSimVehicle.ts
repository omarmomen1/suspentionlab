/**
 * lib/lapSimVehicle.ts
 *
 * The `vehicle` block /lap-sim posts to /api/v1/lap-sim/simulate, using the
 * names LapSimVehicleParams (physics/lap_sim.py) actually reads.
 *
 * The page used to send `wheelbase`, `h_cog` and `cog_dist_front`. The solver's
 * constructor has no alias for any of them and no attribute of those names, so
 * they were dropped without an error and the solver kept its GT3 defaults
 * (wheelbase 2.65 m, CG 0.42 m, front weight 0.48). It also never sent track
 * width, so every car ran on 1.62 / 1.60 m. The names accepted are:
 *
 *   wheelbase_m, cg_height_m          direct attributes
 *   weight_dist_front                 front share of weight (b / L)
 *   track_front_m, track_rear_m       track widths
 *
 * cog_dist_front on the page is the distance from the CG to the FRONT axle, so
 * the front weight share is (wheelbase - cog_dist_front) / wheelbase.
 */

export interface LapSimVehicleCfg {
  mass: number;
  power_kw: number;
  tire_mu: number;
  brake_bias_front: number; // percent
  cl: number;
  cd: number;
  aero_balance_front: number; // percent
  frontal_area: number;
  front_spring_rate: number;
  rear_spring_rate: number;
  front_arb: number;
  rear_arb: number;
  front_rc_height: number;
  rear_rc_height: number;
  static_rh_front_mm: number;
  static_rh_rear_mm: number;
  wheelbase: number;
  cog_dist_front: number;
  h_cog: number;
  track_width_f: number;
  track_width_r: number;
}

/** Front share of static weight from the CG's distance to the front axle. */
export function frontWeightShare(wheelbase: number, cogDistFront: number): number {
  return (wheelbase - cogDistFront) / wheelbase;
}

export function buildLapSimVehicle(cfg: LapSimVehicleCfg): Record<string, number> {
  return {
    total_mass: cfg.mass,
    wheelbase_m: cfg.wheelbase,
    weight_dist_front: frontWeightShare(cfg.wheelbase, cfg.cog_dist_front),
    cg_height_m: cfg.h_cog,
    track_front_m: cfg.track_width_f,
    track_rear_m: cfg.track_width_r,
    max_power_kw: cfg.power_kw,
    brake_front_bias: cfg.brake_bias_front / 100,
    cl_base: cfg.cl,
    cd_base: cfg.cd,
    aero_balance_front: cfg.aero_balance_front / 100.0,
    frontal_area: cfg.frontal_area,
    tire_mu: cfg.tire_mu,
    front_spring_rate: cfg.front_spring_rate,
    rear_spring_rate: cfg.rear_spring_rate,
    front_arb: cfg.front_arb,
    rear_arb: cfg.rear_arb,
    front_rc_height: cfg.front_rc_height,
    rear_rc_height: cfg.rear_rc_height,
    static_rh_front_mm: cfg.static_rh_front_mm,
    static_rh_rear_mm: cfg.static_rh_rear_mm,
  };
}
