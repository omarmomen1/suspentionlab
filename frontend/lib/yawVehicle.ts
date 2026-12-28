/**
 * lib/yawVehicle.ts
 *
 * What /yaw-dynamics sends the bicycle model for a workspace vehicle.
 *
 * The page seeded mass and wheelbase from the workspace and left the rest at
 * the values of the built-in 800 kg car (Iz 1200 kg m2, Ca 120/140 kN/rad,
 * CoG at mid-wheelbase). Those four numbers are not independent of mass:
 *   Iz/m   = 1.5 m2 at 800 kg, 0.91 m2 at 1320 kg
 *   Ca/m   = 150/175 N/rad per kg at 800 kg, 91/106 at 1320 kg
 * so every understeer and stability metric answered a different car.
 *
 * The workspace vehicle carries mass, wheelbase, track and CG height. It does
 * not carry yaw inertia, weight distribution or tyre data, so none of the four
 * can be MEASURED here. They are ESTIMATED from the generic car:
 *   - Iz: radius of gyration scales with wheelbase, Iz = m * (kappa * L)^2,
 *     kappa fixed by the generic car (1200 = 800 * (kappa * 2.7)^2).
 *   - Ca: axle cornering stiffness scales with mass (same tyre type, load
 *     proportional). This is a linear-in-load assumption; real tyres are
 *     sub-linear. Understeer gradient K_us = m/L (b/Cf - a/Cr) is unchanged by
 *     it, so the page no longer invents an understeer change from mass alone.
 *   - CoG: mid-wheelbase (50/50), as before.
 * The page says so. A value the user types is theirs and is never re-derived.
 */

export const YAW_REFERENCE = {
  mass: 800.0,
  Iz: 1200.0,
  wheelbase: 2.7,
  C_alpha_front: 120_000.0,
  C_alpha_rear: 140_000.0,
} as const;

export type YawEstimatedField = "Iz" | "cog_dist_front" | "C_alpha_front" | "C_alpha_rear";
export const YAW_ESTIMATED_FIELDS: YawEstimatedField[] = ["Iz", "cog_dist_front", "C_alpha_front", "C_alpha_rear"];

/** The solver fields the backend reads from `params`. Cornering stiffness is
 *  optional on the wire: a value the page estimated is not data, so it is not
 *  sent, and the backend answers from the assumed tyre set evaluated at this
 *  car's static axle loads. */
export interface YawSolverParams {
  mass: number;
  Iz: number;
  wheelbase: number;
  cog_dist_front: number;
  C_alpha_front?: number;
  C_alpha_rear?: number;
}

/** Page state: solver fields plus which estimated fields the user typed. */
export interface YawPageParams {
  entered: YawEstimatedField[];
  mass: number;
  Iz: number;
  wheelbase: number;
  cog_dist_front: number;
  C_alpha_front: number;
  C_alpha_rear: number;
}

export type YawProvenance = "generic" | "estimate" | "entered";

const ok = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x) && x > 0;

export function estimateYawFields(mass: number, wheelbase: number): Record<YawEstimatedField, number> {
  const kappa2 = YAW_REFERENCE.Iz / (YAW_REFERENCE.mass * YAW_REFERENCE.wheelbase ** 2);
  const s = mass / YAW_REFERENCE.mass;
  return {
    Iz: mass * kappa2 * wheelbase ** 2,
    cog_dist_front: Number((wheelbase / 2).toFixed(3)),
    C_alpha_front: YAW_REFERENCE.C_alpha_front * s,
    C_alpha_rear: YAW_REFERENCE.C_alpha_rear * s,
  };
}

function rederive(p: YawPageParams): YawPageParams {
  const est = estimateYawFields(p.mass, p.wheelbase);
  const next = { ...p };
  for (const f of YAW_ESTIMATED_FIELDS) if (!p.entered.includes(f)) next[f] = est[f];
  return next;
}

/** Apply one user edit. Estimated fields the user types become `entered`; a
 *  mass or wheelbase edit re-derives the estimates the user has not typed. */
export function applyYawEdit(p: YawPageParams, patch: Partial<YawSolverParams>): YawPageParams {
  const entered = new Set(p.entered);
  for (const f of YAW_ESTIMATED_FIELDS) if (f in patch) entered.add(f);
  return rederive({ ...p, ...patch, entered: [...entered] });
}

/** Seed from the workspace vehicle. Missing or non-positive values keep what is there. */
export function seedYawFromVehicle(
  p: YawPageParams,
  vehicle: {
    mass_kg?: number | null;
    wheelbase_m?: number | null;
    /** Front share of the weight, 0..1, when the vehicle carries one. */
    weight_dist_front?: number | null;
  },
): YawPageParams {
  const mass = ok(vehicle.mass_kg) ? vehicle.mass_kg : p.mass;
  const wheelbase = ok(vehicle.wheelbase_m) ? vehicle.wheelbase_m : p.wheelbase;
  const next = rederive({ ...p, mass, wheelbase });
  // A split the vehicle actually carries sets the CoG. Without one the page keeps
  // mid-wheelbase and says so; the gradient is then neutral by construction and the
  // label has to carry that, not a plausible-looking number.
  const wdf = vehicle.weight_dist_front;
  if (typeof wdf === "number" && Number.isFinite(wdf) && wdf > 0 && wdf < 1
      && !p.entered.includes("cog_dist_front")) {
    next.cog_dist_front = Number((wheelbase * (1 - wdf)).toFixed(3));
  }
  return next;
}

export function yawProvenance(p: YawPageParams, field: YawEstimatedField): YawProvenance {
  if (p.entered.includes(field)) return "entered";
  const atReference = p.mass === YAW_REFERENCE.mass && p.wheelbase === YAW_REFERENCE.wheelbase;
  return atReference ? "generic" : "estimate";
}

/** Whether the stiffnesses going to the solver are this page's estimates rather
 *  than data the user typed. The backend labels a supplied stiffness "user
 *  input"; with this flag set it says "configured value" instead, which is what
 *  a number scaled from the generic car is. The values still go to the solver
 *  either way, so the answer is for this vehicle. */
export function yawRequestEstimated(p: YawPageParams): boolean {
  return yawProvenance(p, "C_alpha_front") !== "entered" || yawProvenance(p, "C_alpha_rear") !== "entered";
}

/** The body `params` for /intelligence/yaw and /yaw/transient: solver fields only. */
export function yawRequestParams(p: YawPageParams): YawSolverParams {
  const out: YawSolverParams = {
    mass: p.mass,
    Iz: p.Iz,
    wheelbase: p.wheelbase,
    cog_dist_front: p.cog_dist_front,
  };
  // Only a value the user typed goes on the wire. An estimate the page made is not
  // data, and sending it invites the next reader to think it answered.
  if (p.entered.includes("C_alpha_front")) out.C_alpha_front = p.C_alpha_front;
  if (p.entered.includes("C_alpha_rear")) out.C_alpha_rear = p.C_alpha_rear;
  return out;
}

/** After a run, show the stiffness the model actually used. The page's own
 *  estimate is not what answered, so the field must not keep showing it. */
export function applyAssumedStiffness(
  p: YawPageParams,
  front?: number | null,
  rear?: number | null,
): YawPageParams {
  const next = { ...p };
  if (typeof front === "number" && Number.isFinite(front) && !p.entered.includes("C_alpha_front")) {
    next.C_alpha_front = front;
  }
  if (typeof rear === "number" && Number.isFinite(rear) && !p.entered.includes("C_alpha_rear")) {
    next.C_alpha_rear = rear;
  }
  return next;
}

export const YAW_PROVENANCE_LABEL: Record<YawProvenance, string> = {
  generic: "source: assumed tyre set at the reference car's axle loads",
  estimate: "source: assumed tyre set at this car's static axle loads",
  entered: "source: user input",
};

export const YAW_ESTIMATE_WARNING =
  "Iz and CoG position are estimated from the generic 800 kg car. Cornering stiffness is assumed: the model evaluates the default tyre coefficients at this car's static axle loads, so it moves with the car but it is not your tyre data. Enter your own values to replace them.";

/** The generic-default sentence, shown while nothing has been typed. The
 *  backend returns the same sentence for the same case (GENERIC_C_ALPHA_WARNING
 *  in physics/yaw_dynamics.py). */
export const YAW_GENERIC_C_ALPHA_WARNING =
  "Cornering stiffness is assumed - the model evaluates the default tyre coefficients at this vehicle's static axle loads. Enter your tire data to replace it.";

export interface YawStiffnessWarning {
  /** The sentence the params panel and the diagram note show. */
  text: string;
  /** True when at least one axle is an estimate scaled to this vehicle. */
  estimated: boolean;
}

/** What the page flags while the axle stiffnesses are not both the user's, or
 *  null once both have been typed. */
export function yawStiffnessWarning(p: YawPageParams): YawStiffnessWarning | null {
  const front = yawProvenance(p, "C_alpha_front");
  const rear = yawProvenance(p, "C_alpha_rear");
  if (front === "entered" && rear === "entered") return null;
  const estimated = front === "estimate" || rear === "estimate";
  return { text: estimated ? YAW_ESTIMATE_WARNING : YAW_GENERIC_C_ALPHA_WARNING, estimated };
}
