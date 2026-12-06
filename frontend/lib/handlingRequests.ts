/**
 * lib/handlingRequests.ts
 *
 * The request bodies /handling sends, built in one place so Setup A, Setup B
 * and the sensitivity sweep cannot drift onto different cars.
 *
 * Before this file, Setup B carried its own mass (1200 kg), CG (0.40 m) and no
 * springs or track, so the backend filled those from its defaults and the A/B
 * delta mixed a different car into the ARB change. The sweep sent no aero and
 * no tyre coefficients, so it ran on solver defaults (C_l 0.1, not the page's
 * 1.65).
 */

import { resolveMotionRatio, wheelRateFromSeatRate } from "./handlingSpringRate";

/**
 * The solver's K_spring is a rate at the wheel. The page holds the rate at the seat, so
 * every request converts it here. A case with no motion ratio uses the labelled
 * class-typical assumption (resolveMotionRatio), so the page solves instead of going blank;
 * the assumption is visible on the page and the engineer can override it.
 */
export function springRateAtTheWheel(
  seatRate: number | null | undefined,
  motionRatio: number | null | undefined,
  corner: "front" | "rear",
): number {
  const { value } = resolveMotionRatio(motionRatio);
  const wheelRate = wheelRateFromSeatRate(seatRate, value);
  if (wheelRate == null) {
    throw new Error(`the ${corner} spring-seat rate must be a positive number`);
  }
  return wheelRate;
}

export interface HandlingPageParams {
  m: number;
  h_cg: number;
  /** Rate at the spring seat, which is what an engineer types. Converted with the motion ratio below. */
  K_spring_f: number;
  K_spring_r: number;
  /** Motion ratio, damper or spring travel over wheel travel. Required: without it there is no wheel rate. */
  MR_f?: number;
  MR_r?: number;
  K_arb_f: number;
  K_arb_r: number;
  tw_f: number;
  tw_r: number;
  C_l: number;
  C_d: number;
  frontal_area: number;
  tire_coeffs: Record<string, number> | null;
  roll_dist?: number;
}

/**
 * Front share of roll stiffness, same formula as handling_model.py: 0.5*K_spring*tw^2 + K_arb
 * per axle, with K_spring converted from the seat rate to the wheel rate first. Without the
 * conversion this share was computed from a rate 1/MR^2 times too stiff.
 */
export function frontRollShare(
  p: Pick<HandlingPageParams, "K_spring_f" | "K_spring_r" | "K_arb_f" | "K_arb_r" | "tw_f" | "tw_r" | "MR_f" | "MR_r">,
  fallback = 0.55,
): number {
  const kf = wheelRateFromSeatRate(p.K_spring_f, resolveMotionRatio(p.MR_f).value);
  const kr = wheelRateFromSeatRate(p.K_spring_r, resolveMotionRatio(p.MR_r).value);
  if (kf == null || kr == null) return fallback;
  const f = 0.5 * kf * p.tw_f * p.tw_f + p.K_arb_f;
  const r = 0.5 * kr * p.tw_r * p.tw_r + p.K_arb_r;
  return f + r > 0 ? f / (f + r) : fallback;
}

/** The full parameter set the page's own car sends. Used for the diagram, the scenario, Setup A and the sweep. */
export function handlingSolverParams(p: HandlingPageParams): Record<string, unknown> {
  return {
    m: p.m,
    h_cg: p.h_cg,
    roll_dist: frontRollShare(p, p.roll_dist),
    // Sent as the seat rate plus its motion ratio: the backend converts through
    // HandlingParams.from_seat_rate, so the conversion exists in one place, not two.
    spring_seat_rate_f: p.K_spring_f,
    spring_seat_rate_r: p.K_spring_r,
    MR_f: resolveMotionRatio(p.MR_f).value,
    MR_r: resolveMotionRatio(p.MR_r).value,
    K_arb_f: p.K_arb_f,
    K_arb_r: p.K_arb_r,
    tw_f: p.tw_f,
    tw_r: p.tw_r,
    C_l: p.C_l,
    C_d: p.C_d,
    frontal_area: p.frontal_area,
    tire_coeffs: p.tire_coeffs,
  };
}

/** Setup B changes the anti-roll bars and nothing else: front +8000, rear -2000 Nm/rad relative to Setup A. */
export const SETUP_B_ARB_DELTA = { front: 8000, rear: -2000 } as const;

/** Setup B: the same car as A (mass, CG, springs, track, aero, tyres) with only the bars changed. */
export function handlingSetupB(a: HandlingPageParams): Record<string, unknown> {
  const b: HandlingPageParams = {
    ...a,
    K_arb_f: a.K_arb_f + SETUP_B_ARB_DELTA.front,
    K_arb_r: Math.max(0, a.K_arb_r + SETUP_B_ARB_DELTA.rear),
    roll_dist: undefined,
  };
  return handlingSolverParams(b);
}

/** Mass sweep range: 80% to 120% of the page's mass, so it brackets the car actually on screen. */
export function massSweepRange(m: number): [number, number] {
  return [0.8 * m, 1.2 * m];
}

export interface SweepPoint {
  value: number;
  kus_linear_deg_per_g: number;
  ay_peak_g: number;
  limiting_axle: string;
}

/**
 * Mass sweep done properly. The backend sweep builds the car once and then
 * assigns `m`, which does not rescale the sprung and unsprung masses the
 * solver actually uses (physics/handling_model.py rescales them only when the
 * car is constructed with m). Here each mass gets its own constructed car, one
 * diagram call per point, with everything else held at the page's values.
 */
export async function massSweep(
  fetchDiagram: (params: Record<string, unknown>) => Promise<any>,
  base: HandlingPageParams,
  masses: number[],
): Promise<SweepPoint[]> {
  return Promise.all(
    masses.map(async (m) => {
      const res = await fetchDiagram(handlingSolverParams({ ...base, m }));
      const d = res?.diagram ?? res;
      return {
        value: Math.round(m * 1e4) / 1e4,
        kus_linear_deg_per_g: d.kus_linear_deg_per_g,
        ay_peak_g: d.ay_peak_g,
        limiting_axle: d.limiting_axle,
      };
    }),
  );
}
