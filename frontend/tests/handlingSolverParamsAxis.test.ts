import { describe, it, expect } from "vitest";
import { handlingSolverParams, frontRollShare } from "../lib/handlingRequests";

/** The handling model holds a wheel rate, not a spring-seat rate.
 *
 * handling_model.py documents K_wheel_f as "Rate at the wheel, in N/m" and applies the motion
 * ratio squared only inside from_seat_rate. The page's spring number was sent under the legacy
 * alias K_spring_f, which means the same wheel rate, so the body said nothing about the axis
 * and the reader could not tell it from the setup page's seat rate. This pins the body to the
 * name the model documents.
 */

const CAR = {
  maneuver_type: "step_steer",
  v_init_kph: 100,
  m: 1200,
  m_uf: 100,
  m_ur: 100,
  h_cg: 0.4,
  roll_dist: 0.55,
  K_spring_f: 30000,
  K_spring_r: 30000,
  K_arb_f: 20000,
  K_arb_r: 10000,
  tw_f: 1.6,
  tw_r: 1.6,
  C_l: 1.65,
  C_d: 0.3,
  frontal_area: 2.2,
  tire_coeffs: null,
};

describe("the handling request body names the spring rate's axis", () => {
  it("sends the rate as K_wheel_f and K_wheel_r", () => {
    const body = handlingSolverParams(CAR as any);
    expect(body.K_wheel_f).toBe(30000);
    expect(body.K_wheel_r).toBe(30000);
  });

  it("does not send the legacy alias, which cannot say which axis it is on", () => {
    const body = handlingSolverParams(CAR as any);
    expect(body).not.toHaveProperty("K_spring_f");
    expect(body).not.toHaveProperty("K_spring_r");
  });

  it("does not convert the number on the way out: the model owns that, and only from a seat rate", () => {
    const body = handlingSolverParams(CAR as any);
    // A wheel rate passes through untouched. If this ever became 30000 * 0.72^2 = 15552 the page
    // would be converting a number it has no motion ratio for.
    expect(body.K_wheel_f).toBe(CAR.K_spring_f);
  });

  it("computes the roll share from the wheel rate the body carries", () => {
    const body = handlingSolverParams(CAR as any) as any;
    const f = 0.5 * body.K_wheel_f * body.tw_f * body.tw_f + body.K_arb_f;
    const r = 0.5 * body.K_wheel_r * body.tw_r * body.tw_r + body.K_arb_r;
    expect(body.roll_dist).toBeCloseTo(f / (f + r), 12);
    expect(frontRollShare(CAR as any)).toBeCloseTo(f / (f + r), 12);
  });
});
