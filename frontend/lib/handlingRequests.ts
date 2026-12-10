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

/** The unsprung mass /handling sends when no vehicle carries one: 100 kg per axle, named on screen so
 *  it is never mistaken for a measurement. */
export const UNSPRUNG_DEFAULT_KG_PER_AXLE = 100.0;

export interface HandlingPageParams {
  m: number;
  /** Unsprung mass, front AXLE: both front corners together (kg). The handling model is per axle. */
  m_uf: number;
  /** Unsprung mass, rear AXLE: both rear corners together (kg). */
  m_ur: number;
  h_cg: number;
  K_spring_f: number;
  K_spring_r: number;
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

/** Front share of roll stiffness, same formula as handling_model.py: 0.5*K_spring*tw^2 + K_arb per axle. */
export function frontRollShare(p: Pick<HandlingPageParams, "K_spring_f" | "K_spring_r" | "K_arb_f" | "K_arb_r" | "tw_f" | "tw_r">, fallback = 0.55): number {
  const f = 0.5 * p.K_spring_f * p.tw_f * p.tw_f + p.K_arb_f;
  const r = 0.5 * p.K_spring_r * p.tw_r * p.tw_r + p.K_arb_r;
  return f + r > 0 ? f / (f + r) : fallback;
}

/** Which wheel rates the person actually supplied. A rate they never touched is not
 *  theirs to send: the model has its own default for it, and sending the page's typed
 *  default hides the fact that nobody chose it. */
export type WheelRateSupplied = { front: boolean; rear: boolean };

/** The full parameter set the page's own car sends. Used for the diagram, the scenario, Setup A and the sweep. */
export function handlingSolverParams(
  p: HandlingPageParams,
  opts?: { wheelRateSupplied?: WheelRateSupplied },
): Record<string, unknown> {
  const supplied = opts?.wheelRateSupplied ?? { front: true, rear: true };
  return {
    m: p.m,
    // Sent explicitly, per axle, because unsprung mass is a property of the axles: the backend keeps
    // it as given and takes the sprung mass out of the total, so this figure does not move when the
    // car's total mass does.
    m_uf: p.m_uf,
    m_ur: p.m_ur,
    h_cg: p.h_cg,
    roll_dist: frontRollShare(p, p.roll_dist),
    // Named for the axis the number is on. The handling model holds a wheel rate (handling_model.py,
    // K_wheel_f) and multiplies a spring-seat rate by the motion ratio squared only inside
    // from_seat_rate; K_spring_f is the legacy alias for the same wheel rate, so sending it here left
    // the reader unable to tell which axis the page's "Front Spring Rate" was on. The setup page's
    // k_spring_front is a seat rate, which is a different number for the same car.
    // Left out entirely when the person never supplied it, so the model's own default
    // applies and the response carries the notice that says a figure was assumed.
    ...(supplied.front ? { K_wheel_f: p.K_spring_f } : {}),
    ...(supplied.rear ? { K_wheel_r: p.K_spring_r } : {}),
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
  fetchDiagram: (params: Record<string, unknown>, runId?: string | null) => Promise<any>,
  base: HandlingPageParams,
  masses: number[],
): Promise<SweepPoint[]> {
  // One sweep is one action, so its points share one run and one charge. The first point
  // opens the run and the server names it; the rest carry the id back and go out
  // together. Only the first point has to finish before the others can start.
  if (masses.length === 0) return [];

  const point = (m: number, res: any): SweepPoint => {
    const d = res?.diagram ?? res;
    return {
      value: Math.round(m * 1e4) / 1e4,
      kus_linear_deg_per_g: d.kus_linear_deg_per_g,
      ay_peak_g: d.ay_peak_g,
      limiting_axle: d.limiting_axle,
    };
  };

  const first = await fetchDiagram(handlingSolverParams({ ...base, m: masses[0] }), null);
  const runId = (first && first.run_id) || null;

  const rest = await Promise.all(
    masses.slice(1).map(async (m) =>
      point(m, await fetchDiagram(handlingSolverParams({ ...base, m }), runId)),
    ),
  );

  return [point(masses[0], first), ...rest];
}
